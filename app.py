from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from src.config import PALETA


def fmt_num(val, dec: int = 2, prefix: str = "", suffix: str = "") -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "N/D"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return str(val)
    if dec <= 0:
        s = f"{num:,.0f}".replace(",", "§").replace(".", ",").replace("§", ".")
    else:
        s = f"{num:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return f"{prefix}{s}{suffix}"


def fmt_pct(val, dec: int = 1) -> str:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "N/D"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return str(val)
    s = f"{num:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")
    return f"{s}%"


def mostrar_tabla(df: pd.DataFrame, dec: int = 2) -> None:
    if df is None or df.empty:
        st.info("Sin datos para mostrar.")
        return

    df_disp = df.copy()
    for col in df_disp.select_dtypes(include=[np.number]).columns:
        es_n = "casos" in col.lower() or col.strip().lower() == "n"
        df_disp[col] = df_disp[col].apply(lambda v: fmt_num(v, dec=0 if es_n else dec))

    st.dataframe(df_disp, use_container_width=True, hide_index=True)


def inyectar_css() -> None:
    st.markdown(
        f"""
        <style>
        .banner-cecre {{
            background: linear-gradient(120deg, {PALETA["azul"]} 0%, {PALETA["turquesa"]} 65%, {PALETA["esmeralda"]} 100%);
            color: #FFFFFF;
            padding: 22px 26px;
            border-radius: 14px;
            margin-bottom: 18px;
        }}
        .banner-cecre h1 {{
            margin: 0 0 6px 0;
            font-size: 1.65rem;
            color: #FFFFFF;
        }}
        .banner-cecre p {{
            margin: 0 0 12px 0;
            font-size: 0.98rem;
            color: rgba(255, 255, 255, 0.94);
        }}
        .banner-cecre .chip {{
            display: inline-block;
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.35);
            color: #FFFFFF;
            padding: 4px 12px;
            border-radius: 999px;
            font-size: 0.82rem;
            margin-right: 8px;
            margin-top: 4px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )
