from __future__ import annotations

import os
import pandas as pd
import requests


def _resolver_token(token: str | None = None) -> str | None:
    if token and str(token).strip():
        return str(token).strip()

    for nombre_env in ("INDEC_API_TOKEN", "API_INDEC_TOKEN", "DATOS_GOB_AR_TOKEN", "TOKEN_INDEC"):
        val = os.getenv(nombre_env)
        if val and str(val).strip():
            return str(val).strip()

    try:
        import streamlit as st

        if "indec" in st.secrets and st.secrets["indec"].get("token"):
            return str(st.secrets["indec"]["token"]).strip()
        if "INDEC_API_TOKEN" in st.secrets:
            return str(st.secrets["INDEC_API_TOKEN"]).strip()
    except Exception:
        pass

    return None


def obtener_serie_ipc(
    token: str | None = None,
    region: str = "Pampeana",
    serie_id: str = "148.3_INUCLEONAL_D_0_14",
) -> pd.DataFrame:
    """
    Obtiene la serie mensual del IPC desde la API de series de datos.gob.ar
    utilizando el token configurado en secretos/entorno.
    """
    token_final = _resolver_token(token)
    url = "https://apis.datos.gob.ar/series/api/series/"
    params = {
        "ids": serie_id,
        "limit": 5000,
    }
    headers = {}
    if token_final:
        headers["Authorization"] = token_final

    resp = requests.get(url, params=params, headers=headers, timeout=20)
    resp.raise_for_status()
    payload = resp.json()

    filas = payload.get("data", [])
    if not filas:
        raise RuntimeError("La API de series no devolvió datos para el IPC solicitado.")

    df_api = pd.DataFrame(filas, columns=["fecha", "ipc"])
    df_api["periodo"] = pd.to_datetime(df_api["fecha"], errors="coerce").dt.strftime("%Y%m")
    df_api["ipc"] = pd.to_numeric(df_api["ipc"], errors="coerce")
    df_api = df_api.dropna(subset=["periodo", "ipc"])
    df_api = df_api[df_api["periodo"].str.len() == 6]
    df_api = df_api.drop_duplicates("periodo").sort_values("periodo").reset_index(drop=True)

    if df_api.empty:
        raise RuntimeError("No se pudieron normalizar filas válidas de IPC desde la respuesta de la API.")

    return df_api[["periodo", "ipc"]]
