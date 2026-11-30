"""Estilo institucional CeCRE: formato numérico es-AR, CSS y estilo unificado de gráficos Plotly."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Constantes de indicadores (UNA sola fuente de verdad para app e informe)
# ---------------------------------------------------------------------------
ESCALA_VULNERABILIDAD = 8
# Cuando procesamiento.py pase a calcular la solvencia sobre 16 puntos, cambiar a 16.
ESCALA_SOLVENCIA = 13

PALETA = {
    "turquesa": "#0097b2",
    "esmeralda": "#01a587",
    "azul": "#1950a3",
    "lima": "#8fc256",
    "acero": "#5c8cab",
    "verde": "#69b42d",
}
TEXTO = "#0F172A"
TEXTO_SUAVE = "#64748B"
BORDE = "#E2E8F0"

RENOMBRES = {
    "Edicion_Cat": "Edición",
    "Edicion": "Edición",
    "s1p2_GeneroEnc": "Género",
    "Tramo_Etario": "Tramo etario",
    "s4p8_Clase": "Clase autopercibida",
    "Ing_Fam_Med_Pond": "Ing. familiar mediano real ($)",
    "Ing_Ind_Med_Pond": "Ing. individual mediano real ($)",
    "Vuln_Eco_Pond": f"Vulnerabilidad (0–{ESCALA_VULNERABILIDAD})",
    "Solvencia_Pond": f"Solvencia (0–{ESCALA_SOLVENCIA})",
}


# ---------------------------------------------------------------------------
# Formato numérico: "." miles, "," decimales
# ---------------------------------------------------------------------------
def _swap(s: str) -> str:
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def fmt_num(x, dec: int = 0, prefix: str = "", suffix: str = "") -> str:
    if x is None or pd.isna(x):
        return "—"
    return f"{prefix}{_swap(f'{x:,.{dec}f}')}{suffix}"


def fmt_pct(x, dec: int = 1) -> str:
    return fmt_num(x, dec, suffix="%")


def fmt_signed(x, dec: int = 1, suffix: str = "") -> str:
    if x is None or pd.isna(x):
        return "—"
    return _swap(f"{x:+,.{dec}f}") + suffix


def niveles_ordenados(serie: pd.Series) -> list[str]:
    """Niveles tipo 'Solvencia baja (0–5)' ordenados por el primer número entre paréntesis."""
    vals = [str(v) for v in pd.Series(serie).dropna().unique() if re.search(r"\(\d+", str(v))]
    return sorted(vals, key=lambda s: int(re.search(r"\((\d+)", s).group(1)))


def fmt_df(df: pd.DataFrame, dec: int = 2):
    """DataFrame -> Styler con números en formato es-AR y encabezados legibles."""
    d = df.copy()
    numericas = [c for c in d.columns if pd.api.types.is_numeric_dtype(d[c])]
    for c in numericas:
        s = d[c]
        if pd.api.types.is_integer_dtype(s):
            n = 0
        else:
            med = s.abs().median()
            n = 0 if (pd.notna(med) and med >= 1000) else dec
        d[c] = s.map(lambda v, n=n: fmt_num(v, n))
    d = d.rename(columns=RENOMBRES)
    nums_ren = [RENOMBRES.get(c, c) for c in numericas]
    return d.style.set_properties(subset=nums_ren, **{"text-align": "right"})


def mostrar_tabla(df: pd.DataFrame, dec: int = 2) -> None:
    st.dataframe(fmt_df(df, dec), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Plotly: estilo común a todos los gráficos
# ---------------------------------------------------------------------------
def estilizar(fig, height: int | None = None):
    n_trazas = len(fig.data)
    fig.update_layout(
        separators=",.",  # decimal "," y miles "."
        font=dict(family="Noto Sans, sans-serif", size=13, color=TEXTO),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title=dict(
            x=0, xanchor="left", y=0.97, yanchor="top",
            font=dict(size=16, color=TEXTO, family="Noto Sans, sans-serif"),
        ),
        legend=dict(
            orientation="h", x=0, xanchor="left", y=1.0, yanchor="bottom",
            title_text="", font=dict(size=12), bgcolor="rgba(0,0,0,0)",
        ),
        margin=dict(t=125 if n_trazas > 1 else 90, l=12, r=16, b=16),
        hoverlabel=dict(font_family="Noto Sans, sans-serif", font_size=12),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=BORDE, ticks="outside", tickcolor=BORDE)
    fig.update_yaxes(gridcolor="#EEF2F6", zeroline=False, showline=False, ticks="")
    if height:
        fig.update_layout(height=height)
    return fig


def mostrar(fig, height: int | None = None) -> None:
    st.plotly_chart(
        estilizar(fig, height),
        use_container_width=True,
        theme=None,
        config={"displaylogo": False, "displayModeBar": False},
    )


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp { font-family: 'Noto Sans', sans-serif; }
.block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1400px; }
footer { visibility: hidden; }

/* Banner */
.banner-cecre {
    background: linear-gradient(110deg, __AZUL__ 0%, __TURQ__ 100%);
    padding: 1.6rem 2rem; border-radius: 16px; color: #fff; margin-bottom: 1.4rem;
    box-shadow: 0 8px 24px rgba(25, 80, 163, .18);
}
.banner-cecre h1 { margin: 0; font-size: 1.65rem; font-weight: 700; color: #fff; line-height: 1.25; }
.banner-cecre p { margin: .5rem 0 0 0; font-size: .92rem; opacity: .92; }
.chip { display: inline-block; background: rgba(255,255,255,.18); border-radius: 999px;
        padding: .18rem .8rem; font-size: .78rem; margin: .7rem .4rem 0 0; }

/* KPIs */
div[data-testid="stMetric"] {
    background: #fff; border: 1px solid __BORDE__; border-top: 3px solid __TURQ__;
    padding: 1rem 1.15rem; border-radius: 14px; box-shadow: 0 1px 3px rgba(15,23,42,.06);
}
div[data-testid="stMetricLabel"] p { font-size: .8rem; color: __SUAVE__; font-weight: 600; }
div[data-testid="stMetricValue"] { color: __AZUL__; font-weight: 700; font-size: 1.75rem; }

/* Pestañas */
button[data-baseweb="tab"] { font-weight: 600; font-size: .95rem; padding: .7rem 1rem; }
button[data-baseweb="tab"][aria-selected="true"] { color: __TURQ__; }
div[data-baseweb="tab-highlight"] { background-color: __TURQ__; height: 3px; }

/* Tarjetas de gráficos y tablas */
div[data-testid="stPlotlyChart"] {
    background: #fff; border: 1px solid __BORDE__; border-radius: 14px;
    padding: .5rem .75rem; box-shadow: 0 1px 3px rgba(15,23,42,.05);
}
div[data-testid="stDataFrame"] { border: 1px solid __BORDE__; border-radius: 12px; overflow: hidden; }
h2, h3 { color: __TEXTO__; font-weight: 700; letter-spacing: -.01em; }
div[data-testid="stExpander"] { border: 1px solid __BORDE__; border-radius: 12px; background: #fff; }

/* Sidebar */
section[data-testid="stSidebar"] { background: #fff; border-right: 1px solid __BORDE__; }
section[data-testid="stSidebar"] h3 { font-size: 1rem; color: __AZUL__; }
.stButton > button, .stDownloadButton > button {
    border-radius: 10px; font-weight: 600; border: 1px solid __TURQ__; color: __TURQ__;
}
.stDownloadButton > button { background: __TURQ__; color: #fff; }
.stDownloadButton > button:hover { background: __AZUL__; border-color: __AZUL__; color: #fff; }
</style>
"""


def inyectar_css() -> None:
    css = (
        _CSS.replace("__AZUL__", PALETA["azul"]).replace("__TURQ__", PALETA["turquesa"])
        .replace("__BORDE__", BORDE).replace("__SUAVE__", TEXTO_SUAVE).replace("__TEXTO__", TEXTO)
    )
    st.markdown(css, unsafe_allow_html=True)
