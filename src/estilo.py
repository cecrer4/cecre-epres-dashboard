from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, ORDEN_EDICIONES, PALETA

TEXTO = "#0F172A"
TEXTO_SUAVE = "#64748B"
BORDE = "#E2E8F0"

RENOMBRES = {
    "Edicion_Cat": "Edición",
    "Edicion": "Edición",
    "EdadEncIntervalo": "Tramo etario",
    "s1p2_GeneroEnc": "Género",
    "Hogares_Pond": "Hogares ponderados",
    "Casos_N": "Casos",
    "Ing_Fam_Med_Pond": "Ing. familiar mediano real",
    "Ing_Fam_Media_Pond": "Ing. familiar Medio ponderado",
    "Ing_Ind_Med_Pond": "Ing. individual Mediano ponderado",
    "Ing_Ind_Media_Pond": "Ing. individual Medio ponderado",
    "Sin_Vuln_Pct": "Sin vulnerabilidad (%)",
    "Vuln_Baja_Pct": "Vulnerabilidad baja (%)",
    "Vuln_Media_Pct": "Vulnerabilidad intermedia (%)",
    "Vuln_Alta_Pct": "Vulnerabilidad Alta (%)",
    "Vuln_Eco_Pond": f"Vulnerabilidad (0–{ESCALA_VULNERABILIDAD})",
    "Solvencia_Pond": f"Solvencia (0–{ESCALA_SOLVENCIA})",
}


def _swap(s: str) -> str:
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_num(x, dec: int = 0, prefix: str = "", suffix: str = "") -> str:
    if x is None or pd.isna(x):
        return "—"
    try:
        val = float(x)
    except (TypeError, ValueError):
        return str(x)
    return f"{prefix}{_swap(f'{val:,.{dec}f}')}{suffix}"


def fmt_pct(x, dec: int = 1) -> str:
    return fmt_num(x, dec=dec, suffix="%")


def niveles_ordenados(serie: pd.Series) -> list[str]:
    vals = [str(v) for v in pd.Series(serie).dropna().unique() if re.search(r"\(\d+", str(v))]
    return sorted(vals, key=lambda s: int(re.search(r"\((\d+)", s).group(1)))


def fmt_df(df: pd.DataFrame, dec: int = 2):
    d = df.copy()
    if "Edicion_Cat" in d.columns:  # orden cronológico de ediciones (A-24, B-24, ...)
        pos = {e: i for i, e in enumerate(ORDEN_EDICIONES)}
        d = d.sort_values(
            "Edicion_Cat", kind="stable",
            key=lambda s: s.astype(str).map(lambda e: pos.get(e, len(pos))),
        )
    numericas = [c for c in d.columns if pd.api.types.is_numeric_dtype(d[c])]
    formatos = {}
    for c in numericas:
        s = d[c]
        if pd.api.types.is_integer_dtype(s):
            n = 0
        else:
            med = s.abs().median()
            n = 0 if (pd.notna(med) and med >= 1000) else dec
        formatos[RENOMBRES.get(c, c)] = lambda v, n=n: fmt_num(v, n)
    d = d.rename(columns=RENOMBRES)
    nums_ren = [RENOMBRES.get(c, c) for c in numericas]
    # Los valores siguen siendo números (solo cambia cómo se muestran), así que
    # al ordenar haciendo clic en un encabezado se ordena numéricamente y no como texto.
    return d.style.format(formatos).set_properties(subset=nums_ren, **{"text-align": "right"})


def mostrar_tabla(df: pd.DataFrame, dec: int = 2) -> None:
    if df is None or df.empty:
        st.info("No hay datos disponibles para mostrar en este cuadro.")
        return
    st.dataframe(fmt_df(df, dec), width="stretch", hide_index=True)


def estilizar(fig, height: int = 390):
    n_trazas = len(fig.data)
    fig.update_layout(
        separators=",.",
        font=dict(family="Plus Jakarta Sans, Noto Sans, sans-serif", size=12, color=TEXTO),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        autosize=True,
        title=dict(
            x=0,
            xanchor="left",
            y=0.98,
            yanchor="top",
            pad=dict(b=12),
            font=dict(size=15, color=TEXTO, family="Plus Jakarta Sans, Noto Sans, sans-serif"),
        ),
        legend=dict(
            orientation="h",
            x=0,
            xanchor="left",
            y=1.05 if n_trazas > 1 else 1.02,
            yanchor="bottom",
            tracegroupgap=12,
            title_text="",
            font=dict(size=11.5),
            bgcolor="rgba(0,0,0,0)",
        ),
        margin=dict(
            t=95 if n_trazas > 1 else 72,
            l=14,
            r=16,
            b=42,
        ),
        hoverlabel=dict(
            bgcolor="#0F172A",
            bordercolor="#0097b2",
            font_color="#FFFFFF",
            font_family="Plus Jakarta Sans, Noto Sans, sans-serif",
            font_size=12,
        ),
    )
    fig.update_xaxes(
        showgrid=False,
        zeroline=False,
        linecolor=BORDE,
        ticks="outside",
        tickcolor=BORDE,
        automargin=True,
    )
    fig.update_yaxes(
        gridcolor="#EEF2F6",
        zeroline=False,
        showline=False,
        ticks="",
        automargin=True,
    )
    if height:
        fig.update_layout(height=height)
    return fig


def mostrar(fig, height: int = 390, key: str | None = None) -> None:
    st.plotly_chart(
        estilizar(fig, height),
        width="stretch",
        theme=None,
        config={"displaylogo": False, "displayModeBar": False, "responsive": True},
        key=key,
    )


_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stApp {
    font-family: 'Plus Jakarta Sans', sans-serif;
    background-color: #F4F8FB;
}
.block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1400px; }
footer { visibility: hidden; }

@keyframes gradShift {
    0% { background-position: 0% 50%; }
    50% { background-position: 100% 50%; }
    100% { background-position: 0% 50%; }
}
.banner-cecre {
    background: linear-gradient(120deg, __AZUL__, __TURQ__, __ESM__);
    background-size: 200% 200%;
    animation: gradShift 12s ease infinite;
    padding: 1.6rem 2rem;
    border-radius: 20px;
    color: #fff;
    margin-bottom: 1.3rem;
    box-shadow: 0 12px 28px rgba(0, 151, 178, 0.22);
}
.banner-cecre h1 {
    margin: 0; font-size: 1.68rem; font-weight: 800; color: #fff; letter-spacing: -0.02em;
}
.banner-cecre p {
    margin: 0.45rem 0 0 0; font-size: 0.93rem; opacity: 0.95; font-weight: 500;
}
.chip {
    display: inline-block;
    background: rgba(255, 255, 255, 0.2);
    border: 1px solid rgba(255, 255, 255, 0.32);
    border-radius: 999px;
    padding: 0.2rem 0.85rem;
    font-size: 0.78rem;
    font-weight: 600;
    margin: 0.7rem 0.45rem 0 0;
}

div[data-testid="stMetric"] {
    background: #fff;
    border: 1px solid __BORDE__;
    border-top: 4px solid __TURQ__;
    padding: 1rem 1.2rem;
    border-radius: 16px;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
    transition: transform 0.2s ease, box-shadow 0.2s ease;
}
div[data-testid="stMetric"]:hover {
    transform: translateY(-2px);
    box-shadow: 0 10px 22px rgba(0, 151, 178, 0.12);
}
div[data-testid="stMetricLabel"] p {
    font-size: 0.78rem; color: __SUAVE__; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em;
}
div[data-testid="stMetricValue"] {
    color: __AZUL__; font-weight: 800; font-size: 1.72rem;
}
/* Que los títulos y valores de las tarjetas no se corten con "…" en pantallas angostas */
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
    white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
    line-height: 1.25 !important;
}
div[data-testid="stMetricValue"], div[data-testid="stMetricValue"] * {
    white-space: nowrap !important; overflow: visible !important; text-overflow: clip !important;
    font-size: clamp(1.15rem, 1.6vw, 1.72rem) !important;
}

div[data-baseweb="tab-list"] {
    gap: 0.5rem;
    background: #FFFFFF;
    padding: 0.4rem;
    border-radius: 16px;
    border: 1px solid __BORDE__;
    margin-bottom: 1.2rem;
}
button[data-baseweb="tab"] {
    border-radius: 12px !important;
    font-weight: 700 !important;
    font-size: 0.93rem !important;
    padding: 0.58rem 1.1rem !important;
    color: __SUAVE__ !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    background: linear-gradient(120deg, __TURQ__, __ESM__) !important;
    color: #FFFFFF !important;
}
div[data-baseweb="tab-highlight"] { display: none !important; }

div[data-testid="stPlotlyChart"],
div[data-testid="stPlotlyChart"] > div,
div[data-testid="stPlotlyChart"] iframe {
    background: #fff;
    border-radius: 16px;
    overflow: visible !important;
}
div[data-testid="stPlotlyChart"] {
    border: 1px solid __BORDE__;
    padding: 0.55rem 0.75rem;
    box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
}
div[data-testid="stDataFrame"] {
    border: 1px solid __BORDE__;
    border-radius: 14px;
    overflow: hidden;
}
h2, h3 { color: __TEXTO__; font-weight: 700; letter-spacing: -0.015em; }

section[data-testid="stSidebar"] {
    background: #fff;
    border-right: 1px solid __BORDE__;
}
section[data-testid="stSidebar"] h3 { font-size: 1rem; color: __AZUL__; font-weight: 800; }

.stDownloadButton > button {
    border-radius: 12px;
    font-weight: 700;
    padding: 0.55rem 1.15rem;
    background: linear-gradient(120deg, __AZUL__, __TURQ__);
    color: #fff;
    border: none;
}
.stDownloadButton > button:hover {
    background: linear-gradient(120deg, __TURQ__, __ESM__);
    color: #fff;
}
</style>
"""


def inyectar_css() -> None:
    css = (
        _CSS.replace("__AZUL__", PALETA["azul"])
        .replace("__TURQ__", PALETA["turquesa"])
        .replace("__ESM__", PALETA["esmeralda"])
        .replace("__BORDE__", BORDE)
        .replace("__SUAVE__", TEXTO_SUAVE)
        .replace("__TEXTO__", TEXTO)
    )
    st.markdown(css, unsafe_allow_html=True)
