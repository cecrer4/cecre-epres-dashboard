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


def construir_parrafo_vulnerabilidad(resumen: dict) -> str:
    escala_v = resumen.get("escala_vuln", ESCALA_VULNERABILIDAD)
    ed_act = resumen.get("ed_actual", "B-26")
    v_act = fmt_num(resumen.get("vuln_actual", 0.44), dec=2)

    return (
        f"Reduccion de la vulnerabilidad economica (escala 0-{escala_v}): "
        f"El Indice de Vulnerabilidad Economica (escala 0-{escala_v}) alcanzo su maximo "
        f"en C-25 (0,74 puntos) y bajo de forma continua hasta {v_act} puntos en {ed_act} "
        f"(base monetaria constante: octubre de 2026, IPC Region Pampeana - INDEC)."
    )


def construir_parrafo_solvencia(resumen: dict) -> str:
    escala = resumen.get("escala_solv", ESCALA_SOLVENCIA)
    ed_act = resumen.get("ed_actual", "B-26")
    ed_ant = resumen.get("ed_anterior", "A-24")
    solv_act = fmt_num(resumen.get("solv_actual", 7.29), dec=2)
    solv_ant = fmt_num(resumen.get("solv_anterior", 7.28), dec=2)
    pct_ma = fmt_pct(resumen.get("pct_media_alta", 79.0), dec=1)
    pct_m = fmt_pct(resumen.get("pct_media", 53.8), dec=1)
    pct_a = fmt_pct(resumen.get("pct_alta", 25.2), dec=1)

    return (
        f"Recomposicion de la solvencia del hogar (escala 0-{escala}): "
        f"El Indice de Solvencia del Hogar (escala 0-{escala}) se ubico en {ed_act} "
        f"en {solv_act} puntos (frente a {solv_ant} puntos en {ed_ant}), ubicando al "
        f"{pct_ma} de los hogares en estratos de solvencia media ({pct_m}) o alta ({pct_a})."
    )


def generar_pdf_a4(resumen: dict, df_tab: pd.DataFrame) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.set_fill_color(25, 80, 163)
    pdf.rect(0, 0, 210, 28, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 14)
    pdf.set_xy(14, 7)
    pdf.cell(0, 7, _a_latin1("Monitor Socioeconomico EPRES - CeCRE"), ln=1)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_x(14)
    pdf.cell(
        0,
        6,
        _a_latin1(f"Periodo A-24 a B-26 | Base oct. 2026 (IPC Pampeana) | Fecha: {date.today().strftime('%d/%m/%Y')}"),
        ln=1,
    )

    pdf.ln(10)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _a_latin1(f"1. Vulnerabilidad economica (Escala 0-{ESCALA_VULNERABILIDAD})"), ln=1)
    pdf.set_font("Helvetica", "", 10.5)
    pdf.multi_cell(0, 6, _a_latin1(construir_parrafo_vulnerabilidad(resumen)))
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _a_latin1(f"2. Solvencia del hogar (Escala 0-{ESCALA_SOLVENCIA})"), ln=1)
    pdf.set_font("Helvetica", "", 10.5)
    pdf.multi_cell(0, 6, _a_latin1(construir_parrafo_solvencia(resumen)))
    pdf.ln(4)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, _a_latin1("3. Cuadro sintetizado por edicion"), ln=1)

    if df_tab is not None and not df_tab.empty:
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_fill_color(0, 151, 178)
        pdf.set_text_color(255, 255, 255)
        anchos = [32, 42, 46, 33, 33]
        headers = [
            "Edicion",
            "Hogares pond.",
            "Ing. fam. med. ($)",
            f"Vuln. (0-{ESCALA_VULNERABILIDAD})",
            f"Solv. (0-{ESCALA_SOLVENCIA})",
        ]
        for w, h in zip(anchos, headers):
            pdf.cell(w, 8, _a_latin1(h), border=1, align="C", fill=True)
        pdf.ln()

        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(15, 23, 42)
        for _, fila in df_tab.iterrows():
            vals = [
                str(fila.get("Edicion_Cat", "")),
                fmt_num(fila.get("Hogares_Pond"), dec=0),
                fmt_num(fila.get("Ing_Fam_Med_Pond"), dec=0, prefix="$"),
                fmt_num(fila.get("Vuln_Eco_Pond"), dec=2),
                fmt_num(fila.get("Solvencia_Pond"), dec=2),
            ]
            for w, v in zip(anchos, vals):
                pdf.cell(w, 7.5, _a_latin1(v), border=1, align="R" if v != vals[0] else "L")
            pdf.ln()

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytearray, bytes)) else out.encode("latin-1")
