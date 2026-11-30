from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA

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


def fmt_signed(x, dec: int = 1, suffix: str = "") -> str:
    if x is None or pd.isna(x):
        return "—"
    try:
        val = float(x)
    except (TypeError, ValueError):
        return str(x)
    return _swap(f"{val:+,.{dec}f}") + suffix


def niveles_ordenados(serie: pd.Series) -> list[str]:
    vals = [str(v) for v in pd.Series(serie).dropna().unique() if re.search(r"\(\d+", str(v))]
    return sorted(vals, key=lambda s: int(re.search(r"\((\d+)", s).group(1)))


def fmt_df(df: pd.DataFrame, dec: int = 2):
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
    if df is None or df.empty:
        st.info("No hay datos disponibles para mostrar en este cuadro.")
        return
    st.dataframe(fmt_df(df, dec), use_container_width=True, hide_index=True)


def estilizar(fig, height: int | None = 420):
    n_trazas = len(fig.data)
    fig.update_layout(
        separators=",.",
        font=dict(family="Noto Sans, sans-serif", size=13, color=TEXTO),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title=dict(
            x=0,
            xanchor="left",
            y=0.98,
            yanchor="top",
            pad=dict(b=18),
            font=dict(size=16, color=TEXTO, family="Noto Sans, sans-serif"),
        ),
        legend=dict(
            orientation="h",
            x=0,
            xanchor="left",
            y=1.06 if n_trazas > 1 else 1.03,
            yanchor="bottom",
            tracegroupgap=12,
            title_text="",
            font=dict(size=12),
            bgcolor="rgba(0,0,0,0)",
        ),
        margin=dict(
            t=155 if n_trazas > 1 else 110,
            l=16,
            r=20,
            b=32,
        ),
        hoverlabel=dict(font_family="Noto Sans, sans-serif", font_size=12),
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=BORDE, ticks="outside", tickcolor=BORDE)
    fig.update_yaxes(gridcolor="#EEF2F6", zeroline=False, showline=False, ticks="")
    if height:
        fig.update_layout(height=height)
    return fig


def mostrar(fig, height: int | None = 420) -> None:
    st.plotly_chart(
        estilizar(fig, height),
        use_container_width=True,
        theme=None,
        config={"displaylogo": False, "displayModeBar": False},
    )


_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp { font-family: 'Noto Sans', sans-serif; }
.block-container { padding-top: 1.8rem; padding-bottom: 3rem; max-width: 1400px; }
footer { visibility: hidden; }

.banner-cecre {
    background: linear-gradient(110deg, __AZUL__ 0%, __TURQ__ 100%);
    padding: 1.5rem 2rem; border-radius: 16px; color: #fff; margin-bottom: 1.3rem;
    box-shadow: 0 8px 24px rgba(25, 80, 163, .16);
}
.banner-cecre h1 { margin: 0; font-size: 1.6rem; font-weight: 700; color: #fff; line-height: 1.25; }
.banner-cecre p { margin: .45rem 0 0 0; font-size: .92rem; opacity: .94; }
.chip { display: inline-block; background: rgba(255,255,255,.18); border-radius: 999px;
        padding: .18rem .8rem; font-size: .78rem; margin: .65rem .4rem 0 0; }

div[data-testid="stMetric"] {
    background: #fff; border: 1px solid __BORDE__; border-top: 3px solid __TURQ__;
    padding: 1rem 1.15rem; border-radius: 14px; box-shadow: 0 1px 3px rgba(15,23,42,.06);
}
div[data-testid="stMetricLabel"] p { font-size: .8rem; color: __SUAVE__; font-weight: 600; }
div[data-testid="stMetricValue"] { color: __AZUL__; font-weight: 700; font-size: 1.7rem; }

button[data-baseweb="tab"] { font-weight: 600; font-size: .95rem; padding: .7rem 1rem; }
button[data-baseweb="tab"][aria-selected="true"] { color: __TURQ__; }
div[data-baseweb="tab-highlight"] { background-color: __TURQ__; height: 3px; }

div[data-testid="stPlotlyChart"] {
    background: #fff; border: 1px solid __BORDE__; border-radius: 14px;
    padding: .55rem .8rem; box-shadow: 0 1px 3px rgba(15,23,42,.05);
}
div[data-testid="stDataFrame"] { border: 1px solid __BORDE__; border-radius: 12px; overflow: hidden; }
h2, h3 { color: __TEXTO__; font-weight: 700; letter-spacing: -.01em; }
div[data-testid="stExpander"] { border: 1px solid __BORDE__; border-radius: 12px; background: #fff; }

section[data-testid="stSidebar"] { background: #fff; border-right: 1px solid __BORDE__; }
section[data-testid="stSidebar"] h3 { font-size: 1rem; color: __AZUL__; }
.stButton > button, .stDownloadButton > button {
    border-radius: 10px; font-weight: 600; border: 1px solid __TURQ__; color: __TURQ__;
}
.stDownloadButton > button { background: __TURQ__; color: #fff; }
.stDownloadButton > button:hover { background: __AZUL__; border-color: __AZUL__; color: #fff; }

.informe-preview {
    background: #fff; border: 1px solid __BORDE__; border-radius: 14px;
    padding: 1.6rem 2rem; box-shadow: 0 2px 8px rgba(15,23,42,.05);
}
</style>
"""


def inyectar_css() -> None:
    css = (
        _CSS.replace("__AZUL__", PALETA["azul"])
        .replace("__TURQ__", PALETA["turquesa"])
        .replace("__BORDE__", BORDE)
        .replace("__SUAVE__", TEXTO_SUAVE)
        .replace("__TEXTO__", TEXTO)
    )
    st.markdown(css, unsafe_allow_html=True)
