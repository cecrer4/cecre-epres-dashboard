"""
Gráficos del informe: usa las MISMAS funciones de `src/graficos.py` que el monitor
y el mismo estilo (`estilizar`), y los exporta a SVG vectorial para el PDF.

Si la exportación a SVG falla (por ejemplo, porque no hay Chrome disponible para
kaleido), el gráfico se inserta como Plotly interactivo y Chrome lo dibuja al
imprimir el PDF.
"""
from __future__ import annotations

import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.estilo import estilizar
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
from src.metricas_eda import (
    construir_tabulado,
    distribucion_niveles_por_edicion,
    estrategias_ajuste_ponderadas,
    fuentes_ingreso_ponderadas,
)

ANCHO_PX, ALTO_PX = 560, 380
FUENTE = "Plus Jakarta Sans, Noto Sans, sans-serif"


def _ajustar_para_pdf(fig, alto: int = ALTO_PX):
    fig = estilizar(fig, height=alto)
    fig.update_layout(
        width=ANCHO_PX,
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        font=dict(family=FUENTE, size=13.5),
        title=dict(font=dict(size=15.5, family=FUENTE)),
        legend=dict(font=dict(size=12)),
        margin=dict(l=18, r=24, b=46),
    )
    return fig


def figuras_informe(df: pd.DataFrame, datos: dict) -> dict:
    """Devuelve {clave: (figura, pie_de_gráfico)}."""
    ea = datos["ed_act"]
    tab = construir_tabulado(df, "Edicion_Cat", observed=True)
    sub_act = df[df["Edicion_Cat"].astype(str) == ea]

    dist_solv = distribucion_niveles_por_edicion(df, "Estrato_Solvencia")
    dist_vuln = distribucion_niveles_por_edicion(df, "Estrato_Vulnerabilidad")
    f_estr_solv = grafico_apilado_estratos(dist_solv)
    f_estr_solv.update_layout(title="Composición de hogares por estrato de solvencia (% PONDH)")
    f_estr_vuln = grafico_apilado_estratos(dist_vuln)
    f_estr_vuln.update_layout(title="Composición de hogares por estrato de vulnerabilidad (% PONDH)")

    cls = datos["clase_total"]
    figs = {
        "vulnerabilidad": (grafico_evolucion_vulnerabilidad(tab), f"Índice medio ponderado por edición, escala 0–{ESCALA_VULNERABILIDAD}."),
        "estratos_vuln": (f_estr_vuln, "Distribución porcentual de hogares ponderados por estrato de vulnerabilidad."),
        "ingreso_real": (grafico_ingreso_real(tab), f"Ingreso familiar real en pesos constantes de {datos['base_txt']}."),
        "ingreso_media": (grafico_ingreso_real_media(tab), f"Ingreso familiar real en pesos constantes de {datos['base_txt']}."),
        "solvencia": (grafico_evolucion_solvencia(tab), f"Índice medio ponderado por edición, escala 0–{ESCALA_SOLVENCIA}."),
        "estratos_solv": (f_estr_solv, "Distribución porcentual de hogares ponderados por estrato de solvencia."),
        "fuentes": (
            grafico_barras_horizontales(fuentes_ingreso_ponderadas(sub_act), f"Fuentes de ingreso del hogar · {ea} (% hogares)", PALETA["azul"]),
            f"Porcentaje de hogares ponderados que declara cada fuente en {ea}.",
        ),
        "ajuste": (
            grafico_barras_horizontales(estrategias_ajuste_ponderadas(sub_act), f"Estrategias de ajuste y ayudas · {ea} (% hogares)", PALETA["turquesa"]),
            f"Porcentaje de hogares ponderados que recurrió a cada estrategia en {ea}.",
        ),
        "genero": (
            grafico_multiserie_dimension(datos["serie_ing_genero"], "Mediana del ingreso individual real por género ($)"),
            "Mediana ponderada (PONDPGE) por edición.",
        ),
        "edad": (
            grafico_multiserie_dimension(datos["serie_ing_edad"], "Mediana del ingreso familiar real por tramo etario ($)"),
            "Tramos etarios del respondente agrupados en intervalos de 15 años.",
        ),
    }
    if cls is not None and not cls.empty:
        figs["clase"] = (
            grafico_por_clase(
                cls, "Vuln_Eco_Pond", f"Vulnerabilidad media por clase autopercibida (0–{ESCALA_VULNERABILIDAD})",
                PALETA["azul"], y_max=max(2.2, float(cls["Vuln_Eco_Pond"].max()) * 1.25),
            ),
            "Acumulado de la serie. Se excluyen clases con menos de 10 casos.",
        )
        figs["clase_solv"] = (
            grafico_por_clase(
                cls, "Solvencia_Pond", f"Solvencia media por clase autopercibida (0–{ESCALA_SOLVENCIA})",
                PALETA["esmeralda"], y_max=max(float(ESCALA_SOLVENCIA) * 0.8, float(cls["Solvencia_Pond"].max()) * 1.25),
            ),
            "Acumulado de la serie. Se excluyen clases con menos de 10 casos.",
        )
    return {k: (_ajustar_para_pdf(f), pie) for k, (f, pie) in figs.items()}


def figura_a_html(fig) -> tuple[str, bool]:
    """(html, es_svg). Intenta SVG vectorial; si no, Plotly interactivo."""
    try:
        svg = fig.to_image(format="svg", width=ANCHO_PX, height=fig.layout.height or ALTO_PX).decode("utf-8")
        if svg.startswith("<?xml"):
            svg = svg.split("?>", 1)[1]
        return svg, True
    except Exception:
        return (
            fig.to_html(full_html=False, include_plotlyjs=False, config={"staticPlot": True, "displayModeBar": False}),
            False,
        )
