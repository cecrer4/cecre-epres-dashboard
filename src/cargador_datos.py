from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

CARPETA_DATA = Path("data")


@st.cache_data(show_spinner=False)
def cargar_base_desde_data(sheet_name: str | None = None) -> pd.DataFrame:
    if not CARPETA_DATA.exists():
        return pd.DataFrame()

    archivos = [
        p for p in CARPETA_DATA.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".xlsx", ".xls", ".csv"}
        and not p.name.startswith("~$")
    ]
    if not archivos:
        return pd.DataFrame()

    archivo_reciente = max(archivos, key=lambda p: p.stat().st_mtime)
    if archivo_reciente.suffix.lower() == ".csv":
        return pd.read_csv(archivo_reciente)

    # Lee siempre la primera hoja (índice 0) sin mostrar el nombre del archivo en UI
    return pd.read_excel(archivo_reciente, sheet_name=0)
