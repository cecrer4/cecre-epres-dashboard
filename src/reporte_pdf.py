from __future__ import annotations

from datetime import date
import io

from fpdf import FPDF
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.estilo import fmt_num, fmt_pct
from src.graficos import (
    grafico_apilado_estratos,
    grafico_barras_horizontales,
    grafico_evolucion_solvencia,
    grafico_evolucion_vulnerabilidad,
    grafico_ingreso_real,
    grafico_ingreso_real_media,
    grafico_multiserie_dimension,
    grafico_por_clase,
)


def _a_latin1(texto: str) -> str:
    reemplazos = {
        "\u2013": "-",
        "\u2014": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "-",
        "\u00a0": " ",
        "\u202f": " ",
        "✦": "*",
    }
    for k, v in reemplazos.items():
        texto = texto.replace(k, v)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


def _grafico_a_png_plotly(fig, width: int = 920, height: int = 440) -> io.BytesIO | None:
    if fig is None:
        return None
    f_clean = go.Figure(fig.to_dict())
    f_clean.update_layout(
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=55, r=30, t=55, b=50),
    )
    img_bytes = f_clean.to_image(format="png", width=width, height=height, scale=2)
    buf = io.BytesIO(img_bytes)
    buf.seek(0)
    return buf


def _a_lista(seq) -> list:
    if seq is None:
        return []
    if isinstance(seq, (pd.Series, pd.Index, np.ndarray)):
        return seq.tolist()
    if isinstance(seq, (list, tuple)):
        return list(seq)
    return [seq]


def _a_flotantes(seq, default_nan: bool = True) -> list[float]:
    out: list[float] = []
    for v in _a_lista(seq):
        if v is None:
            out.append(np.nan if default_nan else 0.0)
            continue
        try:
            if pd.isna(v):
                out.append(np.nan if default_nan else 0.0)
                continue
        except (TypeError, ValueError):
            pass
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            out.append(np.nan if default_nan else 0.0)
    return out


def _a_categorias(seq) -> list[str]:
    out: list[str] = []
    for v in _a_lista(seq):
        if v is None:
            out.append("")
            continue
        try:
            if pd.isna(v):
                out.append("")
                continue
        except (TypeError, ValueError):
            pass
        out.append(str(v))
    return out


def _paleta_extendida() -> list[str]:
    return [
        PALETA.get("azul", "#1950A3"),
        PALETA.get("turquesa", "#0097B2"),
        PALETA.get("esmeralda", "#01A587"),
        "#D97706",
        "#7C3AED",
        "#DC2626",
        "#0284C7",
        "#059669",
        "#EA580C",
        "#4F46E5",
        "#BE123C",
        "#0D9488",
        "#B45309",
        "#6D28D9",
        "#1D4ED8",
        "#15803D",
        "#9333EA",
        "#334155",
    ]


def _resolver_color_traza(traza, fallback_idx: int = 0, total_trazas: int = 1):
    paleta_def = _paleta_extendida()
    default_col = paleta_def[fallback_idx % len(paleta_def)]

    if total_trazas > 6:
        return default_col

    tipo = getattr(traza, "type", "scatter")
    if tipo == "bar":
        marker = getattr(traza, "marker", None)
        col = getattr(marker, "color", None) if marker is not None else None
        if col is None:
            return default_col
        if isinstance(col, str):
            return col
        col_list = _a_lista(col)
        if len(col_list) == 1 and isinstance(col_list[0], str):
            return col_list[0]
        if len(col_list) > 1 and all(isinstance(c, str) for c in col_list):
            return col_list
        return default_col

    line = getattr(traza, "line", None)
    col = getattr(line, "color", None) if line is not None else None
    if isinstance(col, str) and col.strip():
        return col
    return default_col


def _fmt_etiqueta_mpl(val: float, es_porcentaje: bool = False, es_moneda: bool = False) -> str:
    if val is None or not np.isfinite(val):
        return ""
    if es_moneda or abs(val) >= 1000:
        s = f"{val:,.0f}".replace(",", "§").replace(".", ",").replace("§", ".")
        return f"${s}"
    if es_porcentaje:
        s = f"{val:,.1f}".replace(",", "§").replace(".", ",").replace("§", ".")
        return f"{s}%"
    s = f"{val:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return s


def _grafico_a_png_matplotlib(fig) -> io.BytesIO | None:
    """Renderizado en matplotlib con leyenda inferior, etiquetas de datos en barras y formato limpio."""
    if fig is None or not getattr(fig, "data", None):
        return None

    titulo = ""
    if getattr(fig, "layout", None) and getattr(fig.layout, "title", None):
        titulo = str(getattr(fig.layout.title, "text", "") or "")

    barmode = str(getattr(getattr(fig, "layout", None), "barmode", "") or "")
    show_legend_layout = getattr(getattr(fig, "layout", None), "showlegend", True)
    n_series = len(fig.data)

    nombres_leyenda = [
        str(getattr(t, "name", "") or "").strip()
        for t in fig.data
        if str(getattr(t, "name", "") or "").strip() and (show_legend_layout is not False)
    ]
    mostrar_leyenda_global = len(nombres_leyenda) > 1
    ncols_leyenda = 5 if len(nombres_leyenda) >= 10 else (3 if len(nombres_leyenda) >= 4 else max(1, len(nombres_leyenda)))
    legend_rows = max(1, (len(nombres_leyenda) + ncols_leyenda - 1) // ncols_leyenda) if mostrar_leyenda_global else 0

    fig_height = 4.2 + (0.32 * legend_rows if mostrar_leyenda_global else 0.0)
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig_mpl, ax = plt.subplots(figsize=(9.0, fig_height), dpi=190)
    fig_mpl.patch.set_facecolor("white")
    ax.set_facecolor("white")

    es_moneda = "$" in titulo
    es_pct_titulo = "%" in titulo

    acum_y_bar: dict[str, float] = {}
    acum_x_barh: dict[str, float] = {}
    tiene_barras_v = False
    tiene_barras_h = False
    max_y_val = 0.0
    max_x_val = 0.0
    max_len_etq_h = 0

    for idx_t, traza in enumerate(fig.data):
        tipo = getattr(traza, "type", "scatter")
        nombre = str(getattr(traza, "name", "") or "").strip()
        mostrar_leyenda = bool(nombre) and mostrar_leyenda_global
        color = _resolver_color_traza(traza, fallback_idx=idx_t, total_trazas=n_series)

        if tipo == "bar":
            orient = getattr(traza, "orientation", "v")
            es_pct = es_pct_titulo or (barmode == "stack")

            if orient == "h":
                tiene_barras_h = True
                y_cats = _a_categorias(getattr(traza, "y", None))
                x_vals = _a_flotantes(getattr(traza, "x", None), default_nan=False)
                n_pts = min(len(y_cats), len(x_vals))
                if n_pts == 0:
                    continue
                y_cats = y_cats[:n_pts]
                x_vals = x_vals[:n_pts]
                for c in y_cats:
                    max_len_etq_h = max(max_len_etq_h, len(c))

                lefts = None
                if barmode == "stack":
                    lefts = [acum_x_barh.get(c, 0.0) for c in y_cats]
                    for c, xv in zip(y_cats, x_vals):
                        acum_x_barh[c] = acum_x_barh.get(c, 0.0) + xv

                barras = ax.barh(
                    y_cats,
                    x_vals,
                    left=lefts,
                    height=0.62,
                    color=color,
                    edgecolor="none",
                    label=nombre if mostrar_leyenda else None,
                )
                ref_max_x = max(x_vals) if x_vals else 0.0
                for idx_b, rect in enumerate(barras):
                    xv = x_vals[idx_b]
                    base_x = lefts[idx_b] if lefts is not None else 0.0
                    fin_x = base_x + xv
                    if np.isfinite(fin_x):
                        max_x_val = max(max_x_val, fin_x)
                    if np.isfinite(xv) and xv > 0:
                        ax.text(
                            fin_x + max(ref_max_x * 0.015, 0.35),
                            rect.get_y() + rect.get_height() / 2.0,
                            _fmt_etiqueta_mpl(xv, es_porcentaje=es_pct, es_moneda=es_moneda),
                            va="center",
                            ha="left",
                            fontsize=8.0,
                            fontweight="bold",
                            color="#0F172A",
                        )
            else:
                tiene_barras_v = True
                x_cats = _a_categorias(getattr(traza, "x", None))
                y_vals = _a_flotantes(getattr(traza, "y", None), default_nan=False)
                n_pts = min(len(x_cats), len(y_vals))
                if n_pts == 0:
                    continue
                x_cats = x_cats[:n_pts]
                y_vals = y_vals[:n_pts]

                bottoms = None
                if barmode == "stack":
                    bottoms = [acum_y_bar.get(c, 0.0) for c in x_cats]
                    for c, yv in zip(x_cats, y_vals):
                        acum_y_bar[c] = acum_y_bar.get(c, 0.0) + yv

                barras = ax.bar(
                    x_cats,
                    y_vals,
                    bottom=bottoms,
                    width=0.58,
                    color=color,
                    edgecolor="none",
                    label=nombre if mostrar_leyenda else None,
                )
                ref_max_y = max(y_vals) if y_vals else 0.0
                for idx_b, rect in enumerate(barras):
                    yv = y_vals[idx_b]
                    base_y = bottoms[idx_b] if bottoms is not None else 0.0
                    top_y = base_y + yv
                    if np.isfinite(top_y):
                        max_y_val = max(max_y_val, top_y)
                    if np.isfinite(yv) and yv > 0:
                        if barmode == "stack":
                            if yv >= 6.0:
                                ax.text(
                                    rect.get_x() + rect.get_width() / 2.0,
                                    base_y + yv / 2.0,
                                    _fmt_etiqueta_mpl(yv, es_porcentaje=True),
                                    ha="center",
                                    va="center",
                                    fontsize=7.3,
                                    fontweight="bold",
                                    color="white",
                                )
                        else:
                            ax.text(
                                rect.get_x() + rect.get_width() / 2.0,
                                top_y + max(ref_max_y * 0.02, 0.04),
                                _fmt_etiqueta_mpl(yv, es_porcentaje=es_pct, es_moneda=es_moneda),
                                ha="center",
                                va="bottom",
                                fontsize=8.0,
                                fontweight="bold",
                                color="#0F172A",
                            )
        else:
            x_cats = _a_categorias(getattr(traza, "x", None))
            y_vals = _a_flotantes(getattr(traza, "y", None), default_nan=True)
            n_pts = min(len(x_cats), len(y_vals))
            if n_pts == 0:
                continue
            x_cats = x_cats[:n_pts]
            y_vals = y_vals[:n_pts]
            fin = [v for v in y_vals if np.isfinite(v)]
            if fin:
                max_y_val = max(max_y_val, max(fin))
            modo = str(getattr(traza, "mode", "lines+markers") or "")
            marker = "o" if "markers" in modo else None
            linestyle = "--" if "dash" in str(getattr(getattr(traza, "line", None), "dash", "") or "") else ("-" if "lines" in modo else "")
            ax.plot(
                x_cats,
                y_vals,
                marker=marker,
                linestyle=linestyle,
                color=color,
                linewidth=1.9 if n_series <= 6 else 1.4,
                markersize=4.8 if n_series <= 6 else 3.6,
                alpha=0.95 if n_series <= 6 else 0.85,
                label=nombre if mostrar_leyenda else None,
            )

    if tiene_barras_v and max_y_val > 0 and barmode != "stack":
        ax.set_ylim(0, max_y_val * 1.18)
    elif barmode == "stack" and max_y_val > 0:
        ax.set_ylim(0, max(100.0, max_y_val * 1.04))

    if tiene_barras_h and max_x_val > 0:
        ax.set_xlim(0, max_x_val * 1.16)

    if es_moneda:
        ax.yaxis.set_major_formatter(
            FuncFormatter(
                lambda v, _: f"${v / 1_000_000:,.1f}M".replace(".", ",")
                if abs(v) >= 1_000_000
                else f"${v:,.0f}".replace(",", ".")
            )
        )
    elif es_pct_titulo or barmode == "stack":
        if tiene_barras_h:
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
        else:
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))

    if titulo:
        ax.set_title(titulo, fontsize=10.8, fontweight="bold", color="#0F172A", pad=12, loc="left")

    if tiene_barras_h:
        ax.grid(axis="x", linestyle="--", alpha=0.35, color="#CBD5E1")
        ax.grid(axis="y", visible=False)
        ax.invert_yaxis()
        plt.xticks(rotation=0, ha="center", fontsize=8)
        plt.yticks(fontsize=8.2)
    else:
        ax.grid(axis="y", linestyle="--", alpha=0.35, color="#CBD5E1")
        ax.grid(axis="x", visible=False)
        plt.xticks(rotation=0, ha="center", fontsize=8.2)
        plt.yticks(fontsize=8)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")

    handles, labels = ax.get_legend_handles_labels()
    if labels:
        ax.legend(
            handles,
            labels,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.14),
            ncol=ncols_leyenda,
            fontsize=7.3,
            frameon=False,
            columnspacing=1.1,
            handletextpad=0.5,
        )

    left_margin = min(0.34, max(0.11, 0.0115 * max_len_etq_h)) if tiene_barras_h else 0.11
    bottom_margin = min(0.36, 0.13 + 0.052 * legend_rows) if labels else 0.13
    fig_mpl.subplots_adjust(left=left_margin, right=0.96, top=0.88, bottom=bottom_margin)

    buf = io.BytesIO()
    fig_mpl.savefig(buf, format="png", dpi=190)
    plt.close(fig_mpl)
    buf.seek(0)
    return buf


def _fig_a_png_buffer(fig, width: int = 920, height: int = 440) -> tuple[io.BytesIO | None, str | None]:
    if fig is None:
        return None, "Sin figura"

    try:
        buf = _grafico_a_png_plotly(fig, width=width, height=height)
        if buf is not None:
            return buf, None
    except Exception:
        pass

    try:
        buf_mpl = _grafico_a_png_matplotlib(fig)
        if buf_mpl is not None:
            return buf_mpl, None
    except Exception as exc_mpl:
        return None, f"Matplotlib: {exc_mpl}"

    return None, "No se pudo generar imagen para el gráfico"


def _insertar_grafico_pdf(pdf: FPDF, fig, ancho_mm: float = 182.0, alto_mm: float = 92.0) -> None:
    buf, err = _fig_a_png_buffer(fig)
    if pdf.get_y() + alto_mm + 10 > 280:
        pdf.add_page()
    pdf.ln(2)
    if buf is not None:
        x_centrado = (210.0 - ancho_mm) / 2.0
        pdf.image(buf, x=x_centrado, w=ancho_mm)
    else:
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.set_text_color(180, 40, 40)
        pdf.multi_cell(0, 5, _a_latin1(f"[No se pudo renderizar el grafico en PNG: {err or 'error desconocido'}]"))
        pdf.set_text_color(15, 23, 42)
    pdf.ln(4)


def construir_secciones_informe_completo(
    resumen: dict,
    df_tab: pd.DataFrame,
    df_fuentes: pd.DataFrame,
    df_ajuste: pd.DataFrame,
    df_gen: pd.DataFrame,
    df_edad: pd.DataFrame,
    df_cls: pd.DataFrame,
    meta: dict | None = None,
) -> list[dict]:
    ev = resumen.get("escala_vuln", ESCALA_VULNERABILIDAD)
    es = resumen.get("escala_solv", ESCALA_SOLVENCIA)
    ed_act = resumen.get("ed_actual", "B-26")
    ed_ant = resumen.get("ed_anterior", "A-24")
    n_tot = fmt_num(resumen.get("n_total", 1831), dec=0)

    base_txt = (meta or {}).get("base_monetaria", "Octubre 2026 (202610)")
    nota_monetaria = f"pesos constantes de {base_txt} (IPC Región Pampeana - INDEC)"

    ing_ant_val = float(resumen.get("ing_fam_anterior", 0.0))
    ing_min_val = float(resumen.get("ing_fam_min", 0.0))
    ing_act_val = float(resumen.get("ing_fam_actual", 0.0))
    var_min_ant = ((ing_min_val / ing_ant_val) - 1.0) * 100.0 if ing_ant_val > 0 else 0.0
    var_act_min = ((ing_act_val / ing_min_val) - 1.0) * 100.0 if ing_min_val > 0 else 0.0

    ing_ant = fmt_num(ing_ant_val, dec=0, prefix="$")
    ing_min = fmt_num(ing_min_val, dec=0, prefix="$")
    ed_min = resumen.get("ed_ing_min", "B-24")
    ing_act = fmt_num(ing_act_val, dec=0, prefix="$")
    ing_media_act = fmt_num(resumen.get("ing_fam_media_actual", 0.0), dec=0, prefix="$")
    ing_media_glob = fmt_num(resumen.get("ing_fam_media_global", 0.0), dec=0, prefix="$")

    v_max = fmt_num(resumen.get("vuln_max", 1.31), dec=2)
    ed_vmax = resumen.get("ed_vuln_max", "B-24")
    v_act = fmt_num(resumen.get("vuln_actual", 1.04), dec=2)
    sin_v = fmt_pct(resumen.get("sin_vuln_actual", 12.0), dec=1)
    v_alta = fmt_pct(resumen.get("vuln_alta_actual", 3.7), dec=1)

    s_act = fmt_num(resumen.get("solv_actual", 7.21), dec=2)
    s_ant = fmt_num(resumen.get("solv_anterior", 7.15), dec=2)
    pct_ma = fmt_pct(resumen.get("pct_media_alta", 62.3), dec=1)
    pct_m = fmt_pct(resumen.get("pct_media", 59.0), dec=1)
    pct_a = fmt_pct(resumen.get("pct_alta", 3.3), dec=1)

    detalle_ed = ""
    if df_tab is not None and not df_tab.empty and "Casos_N" in df_tab.columns:
        partes = [f"{r['Edicion_Cat']}: {int(r['Casos_N'])}" for _, r in df_tab.iterrows()]
        detalle_ed = f" ({'; '.join(partes)})"

    txt_fuentes = ""
    if df_fuentes is not None and not df_fuentes.empty:
        f_ord = df_fuentes.sort_values("Pct", ascending=False)
        items_f = [f"{r['Concepto'].lower()} ({fmt_pct(r['Pct'], 1)})" for _, r in f_ord.iterrows()]
        if len(items_f) >= 3:
            txt_fuentes = (
                f"En el consolidado ponderado (PONDH) de las ediciones analizadas, "
                f"el {items_f[0].split(' (')[1][:-1]} de los hogares declara percibir {items_f[0].split(' (')[0]}, "
                f"el {items_f[1].split(' (')[1][:-1]} recibe {items_f[1].split(' (')[0]} y "
                f"el {items_f[2].split(' (')[1][:-1]} obtiene ingresos por {items_f[2].split(' (')[0]}. "
                f"Con menor cobertura aparecen {', '.join(items_f[3:])}."
            )

    txt_ajuste = ""
    if df_ajuste is not None and not df_ajuste.empty:
        a_ord = df_ajuste.sort_values("Pct", ascending=False)
        items_a = [f"{r['Concepto'].lower()} ({fmt_pct(r['Pct'], 1)})" for _, r in a_ord.iterrows()]
        txt_ajuste = (
            f"En cuanto a los mecanismos de defensa frente a restricciones presupuestarias en el acumulado, "
            f"los hogares recurrieron principalmente a {', '.join(items_a)}."
        )

    txt_genero = ""
    if df_gen is not None and not df_gen.empty and len(df_gen) >= 2:
        g_map = {str(r["s1p2_GeneroEnc"]).strip(): r for _, r in df_gen.iterrows()}
        if "Mujer" in g_map and "Varón" in g_map:
            m = g_map["Mujer"]
            v = g_map["Varón"]
            ing_m = float(m["Ing_Ind_Med_Pond"])
            ing_v = float(v["Ing_Ind_Med_Pond"])
            brecha = ((ing_m / ing_v) - 1.0) * 100.0 if ing_v > 0 else 0.0
            txt_genero = (
                f"La desagregación sociodemográfica muestra que la mediana ponderada del ingreso familiar real "
                f"se ubica en {fmt_num(m['Ing_Fam_Med_Pond'], 0, prefix='$')} (media: {fmt_num(m.get('Ing_Fam_Media_Pond', m['Ing_Fam_Med_Pond']), 0, prefix='$')}) "
                f"en hogares con respondente mujer (N={int(m['Casos_N'])}) frente a {fmt_num(v['Ing_Fam_Med_Pond'], 0, prefix='$')} "
                f"(media: {fmt_num(v.get('Ing_Fam_Media_Pond', v['Ing_Fam_Med_Pond']), 0, prefix='$')}) en hogares con respondente varón (N={int(v['Casos_N'])}). "
                f"En el ingreso individual real la mediana femenina ({fmt_num(ing_m, 0, prefix='$')}) se ubica un {fmt_pct(abs(brecha), 1)} "
                f"por debajo de la masculina ({fmt_num(ing_v, 0, prefix='$')}), con una vulnerabilidad media de {fmt_num(m['Vuln_Eco_Pond'], 2)} "
                f"en mujeres frente a {fmt_num(v['Vuln_Eco_Pond'], 2)} en varones."
            )

    txt_edad = (
        "Por grupos de edad, los tramos activos centrales (30 a 59 años) concentran las mayores medias y medianas de ingreso "
        "familiar e individual real y mayor respaldo patrimonial, con bajos niveles de vulnerabilidad. En contraste, "
        "los jóvenes de 15 a 24 años y los adultos mayores de 75 años o más presentan menores ingresos reales "
        "y mayor exposición económica relativa."
    )

    bullets_clase = []
    if df_cls is not None and not df_cls.empty:
        for _, r in df_cls.iterrows():
            bullets_clase.append(
                f"Clase {r['Clase']} (N={int(r['Casos_N'])}): Vulnerabilidad media de "
                f"{fmt_num(r['Vuln_Eco_Pond'], 2)} puntos, solvencia media de "
                f"{fmt_num(r['Solvencia_Pond'], 2)} puntos, mediana de ingreso familiar real de "
                f"{fmt_num(r['Ing_Fam_Med_Pond'], 0, prefix='$')} y media de "
                f"{fmt_num(r.get('Ing_Fam_Media_Pond', r['Ing_Fam_Med_Pond']), 0, prefix='$')}."
            )

    return [
        {
            "titulo": "1. Resumen Ejecutivo",
            "parrafos": [
                (
                    f"El presente documento sintetiza la arquitectura metodológica del procesamiento de datos, "
                    f"los criterios de ponderación y deflación, y los principales resultados del análisis exploratorio (EDA) "
                    f"y de los indicadores sintéticos construidos sobre el módulo socioeconómico de la Encuesta de Percepción "
                    f"y Realidad Económica y Social (EPRES) a lo largo de seis ondas consecutivas ({ed_ant} a {ed_act}, "
                    f"N={n_tot} registros; ingresos expresados en {nota_monetaria})."
                ),
                (
                    f"Trayectoria del ingreso familiar real: Medida en {nota_monetaria}, la mediana ponderada del ingreso "
                    f"familiar descendió de {ing_ant} en {ed_ant} a un piso de {ing_min} en {ed_min} ({fmt_pct(var_min_ant, 1)}), "
                    f"inició una recuperación sostenida (+{fmt_pct(var_act_min, 1)} frente a {ed_min}) y cerró en {ing_act} en {ed_act} "
                    f"(media ponderada en {ed_act}: {ing_media_act}; media acumulada: {ing_media_glob})."
                ),
                (
                    f"Evolución de la vulnerabilidad económica (escala 0–{ev}): El Índice de Vulnerabilidad Económica "
                    f"alcanzó su máximo en {ed_vmax} ({v_max} puntos) y bajó de forma continua hasta {v_act} puntos en "
                    f"{ed_act}, edición en la que el {sin_v} de los hogares ponderados no presenta indicadores de "
                    f"vulnerabilidad (puntaje 0) y solo el {v_alta} registra vulnerabilidad alta (6–{ev} puntos)."
                ),
                (
                    f"Recomposición de la solvencia del hogar (escala 0–{es}): El Índice de Solvencia del Hogar "
                    f"retornó en {ed_act} a {s_act} puntos (superando los {s_ant} puntos de {ed_ant}), ubicando al "
                    f"{pct_ma} de los hogares en estratos de solvencia media ({pct_m}, 6–10 pts) o alta ({pct_a}, 11–{es} pts)."
                ),
            ],
            "bullets": [],
            "tabla": None,
            "graficos": [],
        },
        {
            "titulo": "2. Metodología y Definición Operativa de los Indicadores",
            "parrafos": [
                (
                    f"Universo muestral, ponderación y deflación: La base consolidada reúne {n_tot} registros distribuidos "
                    f"de manera equilibrada entre las seis ediciones{detalle_ed}. Todas las estimaciones de hogar utilizan "
                    f"el ponderador PONDH, mientras que las individuales emplean PONDPGE. Los ingresos nominales imputados "
                    f"por punto medio de tramo (s4p14_IngresoFamiliar y s4p15_IngresoIndividual) se expresan en {nota_monetaria}."
                ),
            ],
            "bullets": [
                (
                    f"Índice de Vulnerabilidad Económica (escala 0 a {ev}): Integra (1) Insuficiencia de ingresos "
                    f"(0–1 pt: 1 si el ingreso no alcanza y tienen dificultades en s4p4_CapacidadAhorro), "
                    f"(2) Privación alimentaria (0 o 2 pts: 2 ante respuesta afirmativa en s4p5_Hambre) y "
                    f"(3) Asistencia externa (0–5 pts: 1 pt por cada ayuda afirmativa en planes nacionales, provinciales, "
                    f"municipales, otros planes o ayuda de allegados en s4p2_*). Tramos: Sin vulnerabilidad (0 pts), "
                    f"Vulnerabilidad baja (1–2 pts), Vulnerabilidad intermedia (3–5 pts) y Vulnerabilidad alta (6–{ev} pts)."
                ),
                (
                    f"Índice de Solvencia del Hogar (escala 0 a {es}): Integra cuatro bloques: "
                    f"(1) Equipamiento y conectividad (0–8 pts: 1 pt por cada ítem válido en s4p10_*, excluyendo moto eléctrica, "
                    f"auto eléctrico y monopatín eléctrico), (2) Movilidad (s4p11_Auto: 0 si no tiene auto, 1 si tiene 1 auto, "
                    f"2 si tiene 2 autos, 3 si tiene 3 autos), (3) Servicio doméstico (s4p13_personalDomestico: 0 si no tiene y 1 si tiene) y "
                    f"(4) Ausencia de ajuste financiero negativo (0–3 pts: 1 pt por cada respuesta 'No' en descapitalización, "
                    f"refinanciamiento y endeudamiento en s4p3_*). Tramos: Solvencia baja (0–5 pts), Solvencia media (6–10 pts) y Solvencia alta (11–{es} pts)."
                ),
            ],
            "tabla": None,
            "graficos": [],
        },
        {
            "titulo": "3. Fuentes de Ingreso y Estrategias de Ajuste Financiero",
            "parrafos": [txt_fuentes, txt_ajuste],
            "bullets": [],
            "tabla": None,
            "graficos": ["fuentes_ajuste"],
        },
        {
            "titulo": "4. Evolución Temporal por Edición (A-24 a B-26)",
            "parrafos": [
                (
                    "La evolución conjunta de los índices sintéticos y del poder adquisitivo familiar real permite "
                    "distinguir un choque inicial entre A-24 y B-24, seguido por una fase de estabilización y mejora "
                    "relativa hacia B-26, donde la solvencia alcanza su máximo de la serie y la vulnerabilidad desciende "
                    "de forma sostenida. Se reportan tanto la mediana como la media ponderada para captar la asimetría "
                    "de la distribución de ingresos."
                )
            ],
            "bullets": [],
            "tabla": "trayectoria",
            "graficos": ["evolucion_vuln_ing", "evolucion_solv_estratos"],
        },
        {
            "titulo": "5. Brechas por Género y Ciclo de Vida (Tramo Etario)",
            "parrafos": [txt_genero, txt_edad],
            "bullets": [],
            "tabla": "genero",
            "graficos": ["genero_edad"],
        },
        {
            "titulo": "6. Validación Externa por Clase Social Autopercibida",
            "parrafos": [
                (
                    "Al cruzar los indicadores sintéticos con la autopercepción de clase social (s4p8_Clase), se "
                    "confirma una gradiente monotónica estricta en todos los estratos con tamaño muestral "
                    "representativo (excluyendo la categoría 'Alta' por baja precisión muestral, N=6), validando "
                    "la capacidad discriminante de ambos índices:"
                )
            ],
            "bullets": bullets_clase,
            "tabla": "clase",
            "graficos": ["clase_social"],
        },
    ]


def generar_pdf_a4(
    resumen: dict,
    df_tab: pd.DataFrame,
    df_fuentes: pd.DataFrame | None = None,
    df_ajuste: pd.DataFrame | None = None,
    df_gen: pd.DataFrame | None = None,
    df_edad: pd.DataFrame | None = None,
    df_cls: pd.DataFrame | None = None,
    meta: dict | None = None,
    df_dist: pd.DataFrame | None = None,
    df_ing_gen: pd.DataFrame | None = None,
    df_ing_edad: pd.DataFrame | None = None,
    df_ing_gen_media: pd.DataFrame | None = None,
    df_ing_edad_media: pd.DataFrame | None = None,
) -> bytes:
    ev = resumen.get("escala_vuln", ESCALA_VULNERABILIDAD)
    es = resumen.get("escala_solv", ESCALA_SOLVENCIA)
    n_tot = fmt_num(resumen.get("n_total", 1831), dec=0)
    base_txt = (meta or {}).get("base_monetaria", "Octubre 2026 (202610)")

    secciones = construir_secciones_informe_completo(
        resumen=resumen,
        df_tab=df_tab,
        df_fuentes=df_fuentes if df_fuentes is not None else pd.DataFrame(),
        df_ajuste=df_ajuste if df_ajuste is not None else pd.DataFrame(),
        df_gen=df_gen if df_gen is not None else pd.DataFrame(),
        df_edad=df_edad if df_edad is not None else pd.DataFrame(),
        df_cls=df_cls if df_cls is not None else pd.DataFrame(),
        meta=meta,
    )

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    pdf.set_fill_color(25, 80, 163)
    pdf.rect(0, 0, 210, 30, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_xy(14, 6)
    pdf.cell(0, 6.5, _a_latin1("CENTRO COORDINADOR REGIONAL DE ESTADISTICA (CeCRE)"), ln=1)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_x(14)
    pdf.cell(0, 6, _a_latin1("Informe Tecnico y Analisis Socioeconomico - EPRES (A-24 a B-26)"), ln=1)
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_x(14)
    pdf.cell(
        0,
        5.5,
        _a_latin1(
            f"N = {n_tot} | Base constante: {base_txt} | Vuln. (0-{ev}) | Solvencia (0-{es}) | {date.today().strftime('%d/%m/%Y')}"
        ),
        ln=1,
    )

    pdf.ln(10)

    for sec in secciones:
        if pdf.get_y() > 245:
            pdf.add_page()

        pdf.set_text_color(25, 80, 163)
        pdf.set_font("Helvetica", "B", 11.5)
        pdf.cell(0, 7.5, _a_latin1(sec["titulo"]), ln=1)

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "", 9.8)
        for p in sec["parrafos"]:
            if not p:
                continue
            pdf.multi_cell(0, 5.2, _a_latin1(p))
            pdf.ln(2)

        for b in sec["bullets"]:
            pdf.set_x(18)
            pdf.multi_cell(0, 5.0, _a_latin1(f"- {b}"))
            pdf.ln(1.5)

        if sec["tabla"] == "trayectoria" and df_tab is not None and not df_tab.empty:
            alto_tabla = 7.0 + 6.5 * len(df_tab) + 4.0
            if pdf.get_y() + alto_tabla > 280:
                pdf.add_page()
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 7.8)
            pdf.set_fill_color(0, 151, 178)
            pdf.set_text_color(255, 255, 255)
            anchos = [15, 13, 21, 20, 20, 20, 36, 37]
            headers = ["Edic.", "N", f"Vuln.(0-{ev})", "Sin Vuln.", "Vuln. Alta", f"Solv.(0-{es})", "Med. Ing. Real", "Media Ing. Real"]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 7.8)
            pdf.set_text_color(15, 23, 42)
            for _, fila in df_tab.iterrows():
                vals = [
                    str(fila.get("Edicion_Cat", "")),
                    fmt_num(fila.get("Casos_N"), 0),
                    fmt_num(fila.get("Vuln_Eco_Pond"), 2),
                    fmt_pct(fila.get("Sin_Vuln_Pct"), 1),
                    fmt_pct(fila.get("Vuln_Alta_Pct"), 1),
                    fmt_num(fila.get("Solvencia_Pond"), 2),
                    fmt_num(fila.get("Ing_Fam_Med_Pond"), 0, prefix="$"),
                    fmt_num(fila.get("Ing_Fam_Media_Pond"), 0, prefix="$"),
                ]
                for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                    pdf.cell(w, 6.5, _a_latin1(v), border=1, align="C" if idx_v == 0 else "R")
                pdf.ln()
            pdf.ln(3)

        elif sec["tabla"] == "genero" and df_gen is not None and not df_gen.empty:
            alto_tabla = 7.0 + 6.5 * len(df_gen) + 4.0
            if pdf.get_y() + alto_tabla > 280:
                pdf.add_page()
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 7.8)
            pdf.set_fill_color(1, 165, 135)
            pdf.set_text_color(255, 255, 255)
            anchos = [22, 14, 21, 21, 36, 37, 36]
            headers = ["Genero", "N", f"Vuln.(0-{ev})", f"Solv.(0-{es})", "Med. Ing. Fam.", "Media Ing. Fam.", "Med. Ing. Ind."]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 7.8)
            pdf.set_text_color(15, 23, 42)
            for _, fila in df_gen.iterrows():
                vals = [
                    str(fila.get("s1p2_GeneroEnc", "")),
                    fmt_num(fila.get("Casos_N"), 0),
                    fmt_num(fila.get("Vuln_Eco_Pond"), 2),
                    fmt_num(fila.get("Solvencia_Pond"), 2),
                    fmt_num(fila.get("Ing_Fam_Med_Pond"), 0, prefix="$"),
                    fmt_num(fila.get("Ing_Fam_Media_Pond"), 0, prefix="$"),
                    fmt_num(fila.get("Ing_Ind_Med_Pond"), 0, prefix="$"),
                ]
                for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                    pdf.cell(w, 6.5, _a_latin1(v), border=1, align="L" if idx_v == 0 else "R")
                pdf.ln()
            pdf.ln(3)

        elif sec["tabla"] == "clase" and df_cls is not None and not df_cls.empty:
            alto_tabla = 7.0 + 6.5 * len(df_cls) + 4.0
            if pdf.get_y() + alto_tabla > 280:
                pdf.add_page()
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 8.0)
            pdf.set_fill_color(25, 80, 163)
            pdf.set_text_color(255, 255, 255)
            anchos = [32, 16, 26, 26, 41, 41]
            headers = ["Clase Autopercibida", "N", f"Vuln.(0-{ev})", f"Solv.(0-{es})", "Med. Ing. Real", "Media Ing. Real"]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 8.0)
            pdf.set_text_color(15, 23, 42)
            for _, fila in df_cls.iterrows():
                vals = [
                    str(fila.get("Clase", "")),
                    fmt_num(fila.get("Casos_N"), 0),
                    fmt_num(fila.get("Vuln_Eco_Pond"), 2),
                    fmt_num(fila.get("Solvencia_Pond"), 2),
                    fmt_num(fila.get("Ing_Fam_Med_Pond"), 0, prefix="$"),
                    fmt_num(fila.get("Ing_Fam_Media_Pond"), 0, prefix="$"),
                ]
                for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                    pdf.cell(w, 6.5, _a_latin1(v), border=1, align="L" if idx_v == 0 else "R")
                pdf.ln()
            pdf.ln(3)

        for bloque_g in sec.get("graficos", []):
            if bloque_g == "fuentes_ajuste":
                if df_fuentes is not None and not df_fuentes.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_barras_horizontales(
                            df_fuentes,
                            "Principales Fuentes de Ingreso del Hogar (%)",
                            PALETA["azul"],
                        ),
                    )
                if df_ajuste is not None and not df_ajuste.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_barras_horizontales(
                            df_ajuste,
                            "Estrategias de Ajuste o Ayuda del Hogar (%)",
                            PALETA["turquesa"],
                        ),
                    )

            elif bloque_g == "evolucion_vuln_ing" and df_tab is not None and not df_tab.empty:
                _insertar_grafico_pdf(pdf, grafico_evolucion_vulnerabilidad(df_tab))
                _insertar_grafico_pdf(pdf, grafico_ingreso_real(df_tab))
                _insertar_grafico_pdf(pdf, grafico_ingreso_real_media(df_tab))

            elif bloque_g == "evolucion_solv_estratos" and df_tab is not None and not df_tab.empty:
                _insertar_grafico_pdf(pdf, grafico_evolucion_solvencia(df_tab))
                if df_dist is not None and not df_dist.empty:
                    _insertar_grafico_pdf(pdf, grafico_apilado_estratos(df_dist))

            elif bloque_g == "genero_edad":
                if df_ing_gen is not None and not df_ing_gen.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
                    )
                if df_ing_gen_media is not None and not df_ing_gen_media.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
                    )
                if df_ing_edad is not None and not df_ing_edad.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
                    )
                if df_ing_edad_media is not None and not df_ing_edad_media.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
                    )

            elif bloque_g == "clase_social" and df_cls is not None and not df_cls.empty:
                _insertar_grafico_pdf(
                    pdf,
                    grafico_por_clase(
                        df_cls,
                        "Vuln_Eco_Pond",
                        f"Vulnerabilidad Media por Clase Autopercibida (0–{ev})",
                        PALETA["azul"],
                        y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)),
                    ),
                )
                _insertar_grafico_pdf(
                    pdf,
                    grafico_por_clase(
                        df_cls,
                        "Solvencia_Pond",
                        f"Solvencia Media por Clase Autopercibida (0–{es})",
                        PALETA["esmeralda"],
                        y_max=max(float(es), float(df_cls["Solvencia_Pond"].max() * 1.2)),
                    ),
                )
                if "Ing_Fam_Media_Pond" in df_cls.columns:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_por_clase(
                            df_cls,
                            "Ing_Fam_Media_Pond",
                            "Ingreso Familiar Medio Real por Clase Autopercibida ($)",
                            PALETA["turquesa"],
                            y_max=max(1.0, float(df_cls["Ing_Fam_Media_Pond"].max() * 1.2)),
                        ),
                    )

        pdf.ln(2)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin-1")
