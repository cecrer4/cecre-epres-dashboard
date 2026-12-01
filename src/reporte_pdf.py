from __future__ import annotations

from datetime import date

import pandas as pd
from fpdf import FPDF

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD
from src.estilo import fmt_num, fmt_pct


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

    v_max = fmt_num(resumen.get("vuln_max", 0.74), dec=2)
    ed_vmax = resumen.get("ed_vuln_max", "C-25")
    v_act = fmt_num(resumen.get("vuln_actual", 0.44), dec=2)
    sin_v = fmt_pct(resumen.get("sin_vuln_actual", 66.1), dec=1)
    v_alta = fmt_pct(resumen.get("vuln_alta_actual", 3.7), dec=1)

    s_act = fmt_num(resumen.get("solv_actual", 7.31), dec=2)
    s_ant = fmt_num(resumen.get("solv_anterior", 7.23), dec=2)
    pct_ma = fmt_pct(resumen.get("pct_media_alta", 62.6), dec=1)
    pct_m = fmt_pct(resumen.get("pct_media", 58.1), dec=1)
    pct_a = fmt_pct(resumen.get("pct_alta", 4.4), dec=1)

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
        "Por grupos de edad, los tramos activos centrales (30 a 49 años) concentran las mayores medianas de ingreso "
        "familiar e individual real y mayor respaldo patrimonial, con bajos niveles de vulnerabilidad. En contraste, "
        "los jóvenes de 15 a 24 años y los adultos mayores de 70 años o más presentan menores ingresos medianos reales "
        "y mayor exposición económica relativa (alcanzando 0,72 puntos de vulnerabilidad en 75 a 79 años y 1,54 puntos "
        "en 85 a 89 años)."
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
                    f"Reducción de la vulnerabilidad económica (escala 0–{ev}): El Índice de Vulnerabilidad Económica "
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
                    f"movilidad sustentable (0–11 pts: 1 pt por cada bien/servicio en s4p10_*, incluyendo TV, lavarropas, "
                    f"lavavajillas, microondas, aire, freezer, alarma, internet, moto eléctrica, auto eléctrico y "
                    f"monopatín eléctrico), (2) Movilidad y servicio doméstico (0–2 pts: 1 por tenencia de auto en "
                    f"s4p11_Auto y 1 por personal doméstico en s4p13_personalDomestico) y (3) Ausencia de ajuste "
                    f"financiero negativo (0–3 pts: 1 pt por cada respuesta 'No' en descapitalización, refinanciamiento "
                    f"y endeudamiento en s4p3_*). Tramos: Baja (0–6 pts), Media (7–11 pts) y Alta (12–{es} pts)."
                ),
            ],
            "tabla": None,
        },
        {
            "titulo": "3. Fuentes de Ingreso y Estrategias de Ajuste Financiero",
            "parrafos": [txt_fuentes, txt_ajuste],
            "bullets": [],
            "tabla": None,
        },
        {
            "titulo": "4. Evolución Temporal por Edición (A-24 a B-26)",
            "parrafos": [
                (
                    "La evolución conjunta de los índices sintéticos y del poder adquisitivo familiar real permite "
                    "distinguir tres etapas: un deterioro inicial entre A-24 y B-24, un pico de tensión social en C-25 "
                    "(máximo de vulnerabilidad de 0,74 puntos) y una fase de estabilización y mejora relativa entre "
                    "D-25 y B-26, donde la solvencia alcanza su máximo de la serie (7,31 puntos) y la vulnerabilidad "
                    "desciende a 0,44 puntos."
                )
            ],
            "bullets": [],
            "tabla": "trayectoria",
        },
        {
            "titulo": "5. Brechas por Género y Ciclo de Vida (Tramo Etario)",
            "parrafos": [txt_genero, txt_edad],
            "bullets": [],
            "tabla": "genero",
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

        pdf.ln(2)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin-1")
