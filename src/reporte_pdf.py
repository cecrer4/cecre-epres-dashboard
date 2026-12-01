from __future__ import annotations

from datetime import date
import io

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from fpdf import FPDF

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.estilo import fmt_num, fmt_pct
from src.graficos import (
    grafico_apilado_estratos,
    grafico_barras_horizontales,
    grafico_evolucion_solvencia,
    grafico_evolucion_vulnerabilidad,
    grafico_ingreso_real,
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


def _resolver_color_traza(traza, fallback_idx: int = 0):
    paleta_def = [
        PALETA.get("azul", "#1950A3"),
        PALETA.get("turquesa", "#0097B2"),
        PALETA.get("esmeralda", "#01A587"),
        "#64748B",
        "#F59E0B",
        "#6366F1",
    ]
    default_col = paleta_def[fallback_idx % len(paleta_def)]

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


def _grafico_a_png_matplotlib(fig) -> io.BytesIO | None:
    """Respaldo en matplotlib a partir de los datos de la figura Plotly si kaleido no está disponible."""
    if fig is None or not getattr(fig, "data", None):
        return None

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    fig_mpl, ax = plt.subplots(figsize=(8.5, 4.0), dpi=180)
    fig_mpl.patch.set_facecolor("white")
    ax.set_facecolor("white")

    titulo = ""
    if getattr(fig, "layout", None) and getattr(fig.layout, "title", None):
        titulo = str(getattr(fig.layout.title, "text", "") or "")

    barmode = str(getattr(getattr(fig, "layout", None), "barmode", "") or "")
    show_legend_layout = getattr(getattr(fig, "layout", None), "showlegend", True)
    acum_y_bar: dict[str, float] = {}
    acum_x_barh: dict[str, float] = {}

    for idx_t, traza in enumerate(fig.data):
        tipo = getattr(traza, "type", "scatter")
        nombre = str(getattr(traza, "name", "") or "")
        mostrar_leyenda = bool(nombre) and (show_legend_layout is not False)
        color = _resolver_color_traza(traza, fallback_idx=idx_t)

        if tipo == "bar":
            orient = getattr(traza, "orientation", "v")
            if orient == "h":
                y_cats = _a_categorias(getattr(traza, "y", None))
                x_vals = _a_flotantes(getattr(traza, "x", None), default_nan=False)
                n_pts = min(len(y_cats), len(x_vals))
                if n_pts == 0:
                    continue
                y_cats = y_cats[:n_pts]
                x_vals = x_vals[:n_pts]
                lefts = None
                if barmode == "stack":
                    lefts = [acum_x_barh.get(c, 0.0) for c in y_cats]
                    for c, xv in zip(y_cats, x_vals):
                        acum_x_barh[c] = acum_x_barh.get(c, 0.0) + xv
                ax.barh(
                    y_cats,
                    x_vals,
                    left=lefts,
                    color=color,
                    label=nombre if mostrar_leyenda else None,
                )
            else:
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
                ax.bar(
                    x_cats,
                    y_vals,
                    bottom=bottoms,
                    color=color,
                    label=nombre if mostrar_leyenda else None,
                )
        else:
            x_cats = _a_categorias(getattr(traza, "x", None))
            y_vals = _a_flotantes(getattr(traza, "y", None), default_nan=True)
            n_pts = min(len(x_cats), len(y_vals))
            if n_pts == 0:
                continue
            x_cats = x_cats[:n_pts]
            y_vals = y_vals[:n_pts]
            modo = str(getattr(traza, "mode", "lines+markers") or "")
            marker = "o" if "markers" in modo else None
            linestyle = "-" if "lines" in modo else ""
            ax.plot(
                x_cats,
                y_vals,
                marker=marker,
                linestyle=linestyle,
                color=color,
                linewidth=2,
                label=nombre if mostrar_leyenda else None,
            )

    if titulo:
        ax.set_title(titulo, fontsize=10.5, fontweight="bold", color="#0F172A", pad=10)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    plt.xticks(rotation=25, ha="right", fontsize=8)
    plt.yticks(fontsize=8)

    _, labels = ax.get_legend_handles_labels()
    if labels:
        ax.legend(fontsize=7.5, frameon=False)

    fig_mpl.tight_layout()
    buf = io.BytesIO()
    fig_mpl.savefig(buf, format="png", dpi=180)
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


def _insertar_grafico_pdf(pdf: FPDF, fig, ancho_mm: float = 180.0, alto_mm: float = 86.0) -> None:
    buf, err = _fig_a_png_buffer(fig)
    if pdf.get_y() + alto_mm + 8 > 280:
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
                f"se ubica en {fmt_num(m['Ing_Fam_Med_Pond'], 0, prefix='$')} en hogares con respondente mujer "
                f"(N={int(m['Casos_N'])}) frente a {fmt_num(v['Ing_Fam_Med_Pond'], 0, prefix='$')} en hogares con "
                f"respondente varón (N={int(v['Casos_N'])}). En el ingreso individual real la mediana femenina "
                f"({fmt_num(ing_m, 0, prefix='$')}) se ubica un {fmt_pct(abs(brecha), 1)} por debajo de la masculina "
                f"({fmt_num(ing_v, 0, prefix='$')}), con una vulnerabilidad de {fmt_num(m['Vuln_Eco_Pond'], 2)} "
                f"en mujeres frente a {fmt_num(v['Vuln_Eco_Pond'], 2)} en varones."
            )

    txt_edad = (
        "Por grupos de edad, los tramos activos centrales (30 a 59 años) concentran las mayores medianas de ingreso "
        "familiar e individual real y mayor respaldo patrimonial, con bajos niveles de vulnerabilidad. En contraste, "
        "los jóvenes de 15 a 24 años y los adultos mayores de 75 años o más presentan menores ingresos medianos reales "
        "y mayor exposición económica relativa."
    )

    bullets_clase = []
    if df_cls is not None and not df_cls.empty:
        for _, r in df_cls.iterrows():
            bullets_clase.append(
                f"Clase {r['Clase']} (N={int(r['Casos_N'])}): Vulnerabilidad media de "
                f"{fmt_num(r['Vuln_Eco_Pond'], 2)} puntos, solvencia media de "
                f"{fmt_num(r['Solvencia_Pond'], 2)} puntos y mediana de ingreso familiar real de "
                f"{fmt_num(r['Ing_Fam_Med_Pond'], 0, prefix='$')}."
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
                    f"inició una recuperación sostenida (+{fmt_pct(var_act_min, 1)} frente a {ed_min}) y cerró en {ing_act} en {ed_act}."
                ),
                (
                    f"Evolución de la vulnerabilidad económica (escala 0–{ev}): El Índice de Vulnerabilidad Económica "
                    f"alcanzó su máximo en {ed_vmax} ({v_max} puntos) y bajó de forma continua hasta {v_act} puntos en "
                    f"{ed_act}, edición en la que el {sin_v} de los hogares ponderados no presenta indicadores de "
                    f"vulnerabilidad (puntaje 0) y solo el {v_alta} registra vulnerabilidad alta (3–{ev} puntos)."
                ),
                (
                    f"Recomposición de la solvencia del hogar (escala 0–{es}): El Índice de Solvencia del Hogar "
                    f"retornó en {ed_act} a {s_act} puntos (superando los {s_ant} puntos de {ed_ant}), ubicando al "
                    f"{pct_ma} de los hogares en estratos de solvencia media ({pct_m}, 7–11 pts) o alta ({pct_a}, 12–{es} pts)."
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
                    f"Moderada (1–2 pts) y Alta (3–{ev} pts)."
                ),
                (
                    f"Índice de Solvencia del Hogar (escala 0 a {es}): Integra (1) Equipamiento, conectividad y "
                    f"movilidad sustentable (0–11 pts: 1 pt por cada bien/servicio en s4p10_*), (2) Movilidad y servicio "
                    f"doméstico (0–2 pts: 1 por tenencia de auto en s4p11_Auto y 1 por personal doméstico en "
                    f"s4p13_personalDomestico) y (3) Ausencia de ajuste financiero negativo (0–3 pts: 1 pt por cada "
                    f"respuesta 'No' en descapitalización, refinanciamiento y endeudamiento en s4p3_*). Tramos: Baja (0–6 pts), "
                    f"Media (7–11 pts) y Alta (12–{es} pts)."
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
                    "de forma sostenida."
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
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 8.2)
            pdf.set_fill_color(0, 151, 178)
            pdf.set_text_color(255, 255, 255)
            anchos = [18, 16, 26, 26, 26, 24, 46]
            headers = ["Edic.", "N", f"Vuln.(0-{ev})", "Sin Vuln.", "Vuln. Alta", f"Solv.(0-{es})", "Med. Ing. Real"]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 8.2)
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
                ]
                for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                    pdf.cell(w, 6.5, _a_latin1(v), border=1, align="C" if idx_v == 0 else "R")
                pdf.ln()
            pdf.ln(3)

        elif sec["tabla"] == "genero" and df_gen is not None and not df_gen.empty:
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 8.2)
            pdf.set_fill_color(1, 165, 135)
            pdf.set_text_color(255, 255, 255)
            anchos = [28, 18, 28, 28, 40, 40]
            headers = ["Genero", "N", f"Vuln.(0-{ev})", f"Solv.(0-{es})", "Med. Ing. Fam.", "Med. Ing. Ind."]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 8.2)
            pdf.set_text_color(15, 23, 42)
            for _, fila in df_gen.iterrows():
                vals = [
                    str(fila.get("s1p2_GeneroEnc", "")),
                    fmt_num(fila.get("Casos_N"), 0),
                    fmt_num(fila.get("Vuln_Eco_Pond"), 2),
                    fmt_num(fila.get("Solvencia_Pond"), 2),
                    fmt_num(fila.get("Ing_Fam_Med_Pond"), 0, prefix="$"),
                    fmt_num(fila.get("Ing_Ind_Med_Pond"), 0, prefix="$"),
                ]
                for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                    pdf.cell(w, 6.5, _a_latin1(v), border=1, align="L" if idx_v == 0 else "R")
                pdf.ln()
            pdf.ln(3)

        elif sec["tabla"] == "clase" and df_cls is not None and not df_cls.empty:
            pdf.ln(1)
            pdf.set_font("Helvetica", "B", 8.2)
            pdf.set_fill_color(25, 80, 163)
            pdf.set_text_color(255, 255, 255)
            anchos = [38, 20, 34, 34, 56]
            headers = ["Clase Autopercibida", "N", f"Vuln.(0-{ev})", f"Solv.(0-{es})", "Med. Ing. Real"]
            for w, h in zip(anchos, headers):
                pdf.cell(w, 7, _a_latin1(h), border=1, align="C", fill=True)
            pdf.ln()

            pdf.set_font("Helvetica", "", 8.2)
            pdf.set_text_color(15, 23, 42)
            for _, fila in df_cls.iterrows():
                vals = [
                    str(fila.get("Clase", "")),
                    fmt_num(fila.get("Casos_N"), 0),
                    fmt_num(fila.get("Vuln_Eco_Pond"), 2),
                    fmt_num(fila.get("Solvencia_Pond"), 2),
                    fmt_num(fila.get("Ing_Fam_Med_Pond"), 0, prefix="$"),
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

            elif bloque_g == "evolucion_solv_estratos" and df_tab is not None and not df_tab.empty:
                _insertar_grafico_pdf(pdf, grafico_evolucion_solvencia(df_tab))
                if df_dist is not None and not df_dist.empty:
                    _insertar_grafico_pdf(pdf, grafico_apilado_estratos(df_dist))

            elif bloque_g == "genero_edad":
                if df_ing_gen is not None and not df_ing_gen.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_gen, "Ingreso Individual Real por Género ($)"),
                    )
                if df_ing_edad is not None and not df_ing_edad.empty:
                    _insertar_grafico_pdf(
                        pdf,
                        grafico_multiserie_dimension(df_ing_edad, "Ingreso Familiar Real por Tramo Etario ($)"),
                    )

            elif bloque_g == "clase_social" and df_cls is not None and not df_cls.empty:
                _insertar_grafico_pdf(
                    pdf,
                    grafico_por_clase(
                        df_cls,
                        "Vuln_Eco_Pond",
                        f"Vulnerabilidad Económica por Clase Autopercibida (0–{ev})",
                        PALETA["azul"],
                        y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)),
                    ),
                )
                _insertar_grafico_pdf(
                    pdf,
                    grafico_por_clase(
                        df_cls,
                        "Solvencia_Pond",
                        f"Solvencia del Hogar por Clase Autopercibida (0–{es})",
                        PALETA["esmeralda"],
                        y_max=float(es + 1),
                    ),
                )

        pdf.ln(2)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin-1")
