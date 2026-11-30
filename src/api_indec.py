from __future__ import annotations

from pathlib import Path
import pandas as pd
import requests


def _cargar_ipc_local(carpeta_data: Path = Path("data")) -> pd.DataFrame:
    """Busca un archivo local de respaldo de IPC en data/ (csv o xlsx)."""
    candidatos = [
        carpeta_data / "ipc_pampeana.csv",
        carpeta_data / "IPC_Pampeana.csv",
        carpeta_data / "IPC.xlsx",
        carpeta_data / "ipc.xlsx",
    ]
    for ruta in candidatos:
        if not ruta.exists():
            continue
        if ruta.suffix.lower() == ".csv":
            df = pd.read_csv(ruta)
        else:
            df = pd.read_excel(ruta)
        if not df.empty:
            return df
    return pd.DataFrame()


def obtener_serie_ipc(
    token: str | None = None,
    region: str = "Pampeana",
    carpeta_data: Path = Path("data"),
) -> pd.DataFrame:
    """
    Obtiene la serie del IPC Nivel General para la Región Pampeana desde la API del INDEC
    o, si no hay conexión/token, desde el archivo de respaldo local en data/.
    """
    url = "https://apis.datos.gob.ar/series/api/series/"
    params = {
        "ids": "148.3_INUCLEONAL_D_0_14",
    }
    headers = {"Authorization": token} if token else {}

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        filas = payload.get("data", [])
        if filas:
            df_api = pd.DataFrame(filas, columns=["fecha", "ipc"])
            df_api["periodo"] = pd.to_datetime(df_api["fecha"], errors="coerce").dt.strftime("%Y%m")
            df_api["ipc"] = pd.to_numeric(df_api["ipc"], errors="coerce")
            df_api = df_api.dropna(subset=["periodo", "ipc"])
            if not df_api.empty:
                return df_api[["periodo", "ipc"]].drop_duplicates("periodo").reset_index(drop=True)
    except Exception:
        pass

    df_local = _cargar_ipc_local(carpeta_data=carpeta_data)
    if not df_local.empty:
        cols_lower = {c.lower(): c for c in df_local.columns}
        col_per = cols_lower.get("periodo") or cols_lower.get("mes") or cols_lower.get("fecha")
        col_val = cols_lower.get("ipc") or cols_lower.get("indice") or cols_lower.get("valor")
        if col_per and col_val:
            out = df_local[[col_per, col_val]].copy()
            out.columns = ["periodo", "ipc"]
            out["periodo"] = out["periodo"].astype(str).str.replace("-", "", regex=False).str.slice(0, 6)
            out["ipc"] = pd.to_numeric(out["ipc"], errors="coerce")
            out = out.dropna(subset=["periodo", "ipc"])
            if not out.empty:
                return out.drop_duplicates("periodo").reset_index(drop=True)

    raise RuntimeError(
        "No se pudo obtener la serie del IPC Región Pampeana ni desde la API del INDEC ni desde respaldo local en data/. "
        "Agregá un archivo de respaldo en data/ (por ejemplo data/ipc_pampeana.csv con columnas 'periodo' e 'ipc') "
        "o configurá el acceso a la API para garantizar ingresos en precios constantes."
    )
