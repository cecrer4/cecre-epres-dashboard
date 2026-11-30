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
        "\u00a0": " ",
        "\u202f": " ",
    }
    for k, v in reemplazos.items():
        texto = texto.replace(k, v)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


def construir_secciones_informe(resumen: dict) -> list[tuple[str, str]]:
    ev = resumen.get("escala_vuln", ESCALA_VULNERABILIDAD)
    es = resumen.get("escala_solv", ESCALA_SOLVENCIA)
    ed_act = resumen.get("ed_actual", "B-26")
    ed_ant = resumen.get("ed_anterior", "A-24")
    n_tot = fmt_num(resumen.get("n_total", 1831), dec=0)

    ing_ant = fmt_num(resumen.get("ing_fam_anterior", 2933036), dec=0, prefix="$")
    ing_min = fmt_num(resumen.get("ing_fam_min", 1292659), dec=0, prefix="$")
    ed_min = resumen.get("ed_ing_min", "B-24")
    ing_act = fmt_num(resumen.get("ing_fam_actual", 1830127), dec=0, prefix="$")

    v_max = fmt_num(resumen.get("vuln_max", 0.74), dec=2)
    ed_vmax = resumen.get("ed_vuln_max", "C-25")
    v_act = fmt_num(resumen.get("vuln_actual", 0.44), dec=2)
    sin_v = fmt_pct(resumen.get("sin_vuln_actual", 66.1), dec=1)
    v_alta = fmt_pct(resumen.get("vuln_alta_actual", 3.7), dec=1)

    s_act = fmt_num(resumen.get("solv_actual", 7.29), dec=2)
    s_ant = fmt_num(resumen.get("solv_anterior", 7.28), dec=2)
    pct_ma = fmt_pct(resumen.get("pct_media_alta", 79.0), dec=1)
    pct_m = fmt_pct(resumen.get("pct_media", 53.8), dec=1)
    pct_a = fmt_pct(resumen.get("pct_alta", 25.2), dec=1)

    return [
        (
            "1. Resumen Ejecutivo",
            (
                f"Sintesis de resultados sobre {n_tot} registros (ediciones {ed_ant} a {ed_act}, "
                f"base monetaria constante de octubre de 2026 - IPC Region Pampeana, INDEC). "
                f"Trayectoria del ingreso familiar real: la mediana ponderada paso de {ing_ant} en {ed_ant} "
                f"a un minimo de {ing_min} en {ed_min}, y se ubica en {ing_act} en {ed_act}. "
                f"Indicador 1 - Vulnerabilidad economica (escala 0-{ev}): alcanzo {v_max} puntos en {ed_vmax} "
                f"y se ubica en {v_act} puntos en {ed_act}, con {sin_v} de hogares sin vulnerabilidad "
                f"y {v_alta} con vulnerabilidad alta. "
                f"Indicador 2 - Solvencia del hogar (escala 0-{es}): se ubico en {ed_act} en {s_act} puntos "
                f"(frente a {s_ant} en {ed_ant}), con {pct_ma} de hogares en solvencia media ({pct_m}) o alta ({pct_a})."
            ),
        ),
        (
            f"2. Indicador 1 - Vulnerabilidad Economica (Escala 0-{ev})",
            (
                f"Construido sobre insuficiencia de ingresos (s4p4_CapacidadAhorro: 0 o 1), "
                f"privacion alimentaria (s4p5_Hambre: 0 o 2) y asistencia externa (s4p2_*: 1 punto por cada "
                f"ayuda afirmativa hasta 5 puntos), en escala de 0 a {ev}. "
                f"En {ed_act} registra {v_act} puntos (maximo de {v_max} en {ed_vmax}), "
                f"con {sin_v} sin vulnerabilidad y {v_alta} en vulnerabilidad alta."
            ),
        ),
        (
            f"3. Indicador 2 - Solvencia del Hogar (Escala 0-{es})",
            (
                f"Construido sobre equipamiento y conectividad (s4p10_*), movilidad y servicio domestico "
                f"(s4p11_Auto y s4p13_personalDomestico) y ausencia de ajuste financiero negativo "
                f"(no descapitalizacion, no refinanciamiento y no endeudamiento en s4p3_*), en escala de 0 a {es}. "
                f"En {ed_act} alcanza {s_act} puntos (frente a {s_ant} en {ed_ant}), "
                f"con {pct_ma} en estratos de solvencia media ({pct_m}) o alta ({pct_a})."
            ),
        ),
        (
            "4. Desagregacion Sociodemografica y Clase Social Autopercibida",
            (
                f"El analisis por genero, tramo etario y clase social autopercibida (s4p8_Clase) "
                f"permite contrastar brechas de ingreso real y el gradiente de vulnerabilidad (0-{ev}) "
                f"y solvencia (0-{es}) entre estratos."
            ),
        ),
    ]


def generar_pdf_a4(resumen: dict, df_tab: pd.DataFrame) -> bytes:
    ev = resumen.get("escala_vuln", ESCALA_VULNERABILIDAD)
    es = resumen.get("escala_solv", ESCALA_SOLVENCIA)

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    pdf.set_fill_color(25, 80, 163)
    pdf.rect(0, 0, 210, 28, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 13.5)
    pdf.set_xy(14, 7)
    pdf.cell(0, 7, _a_latin1("Monitor Socioeconomico EPRES - CeCRE"), ln=1)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_x(14)
    pdf.cell(
        0,
        6,
        _a_latin1(f"Base oct. 2026 (IPC Pampeana) | Vuln. 0-{ev} | Solvencia 0-{es} | {date.today().strftime('%d/%m/%Y')}"),
        ln=1,
    )

    pdf.ln(10)
    for titulo_sec, cuerpo in construir_secciones_informe(resumen):
        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "B", 11.5)
        pdf.cell(0, 7, _a_latin1(titulo_sec), ln=1)
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5.5, _a_latin1(cuerpo))
        pdf.ln(3)

    pdf.set_font("Helvetica", "B", 11.5)
    pdf.cell(0, 7, _a_latin1("5. Trayectoria por edicion"), ln=1)

    if df_tab is not None and not df_tab.empty:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_fill_color(0, 151, 178)
        pdf.set_text_color(255, 255, 255)
        anchos = [24, 34, 36, 26, 26, 40]
        headers = [
            "Edicion",
            "Hogares pond.",
            "Ing. fam. med. ($)",
            f"Vuln. (0-{ev})",
            f"Solv. (0-{es})",
            "Sin vuln. / Alta",
        ]
        for w, h in zip(anchos, headers):
            pdf.cell(w, 7.5, _a_latin1(h), border=1, align="C", fill=True)
        pdf.ln()

        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(15, 23, 42)
        for _, fila in df_tab.iterrows():
            sv_txt = f"{fmt_num(fila.get('Sin_Vuln_Pct'), dec=1)} / {fmt_num(fila.get('Vuln_Alta_Pct'), dec=1)}"
            vals = [
                str(fila.get("Edicion_Cat", "")),
                fmt_num(fila.get("Hogares_Pond"), dec=0),
                fmt_num(fila.get("Ing_Fam_Med_Pond"), dec=0, prefix="$"),
                fmt_num(fila.get("Vuln_Eco_Pond"), dec=2),
                fmt_num(fila.get("Solvencia_Pond"), dec=2),
                sv_txt,
            ]
            for idx_v, (w, v) in enumerate(zip(anchos, vals)):
                pdf.cell(w, 7, _a_latin1(v), border=1, align="L" if idx_v == 0 else "R")
            pdf.ln()

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin-1")
