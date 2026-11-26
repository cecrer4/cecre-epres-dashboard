from pathlib import Path
import pandas as pd
import streamlit as st


def _ultimo_archivo_en_data(extension: str) -> Path | None:
    carpeta = Path("data")
    if not carpeta.exists():
        return None
    archivos = [
        p for p in carpeta.iterdir()
        if p.is_file() and p.suffix.lower() == extension.lower()
    ]
    if not archivos:
        return None
    return max(archivos, key=lambda p: p.stat().st_mtime)


@st.cache_data(ttl=3600, show_spinner="Cargando base EPRES desde data/...")
def cargar_excel_desde_carpeta_drive() -> tuple[pd.DataFrame, str]:
    archivo_xlsx = _ultimo_archivo_en_data(".xlsx")
    if archivo_xlsx is None:
        raise FileNotFoundError("No se encontró ningún archivo .xlsx dentro de la carpeta data/.")
    sheet_name = st.secrets.get("drive", {}).get("sheet_name", "Base de datos Ingresos")
    return pd.read_excel(archivo_xlsx, sheet_name=sheet_name), archivo_xlsx.name


@st.cache_data(ttl=3600, show_spinner="Cargando último informe PDF desde data/...")
def cargar_ultimo_pdf_desde_carpeta_drive() -> tuple[bytes | None, str | None]:
    archivo_pdf = _ultimo_archivo_en_data(".pdf")
    if archivo_pdf is None:
        return None, None
    return archivo_pdf.read_bytes(), archivo_pdf.name
