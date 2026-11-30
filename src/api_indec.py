from __future__ import annotations

import pandas as pd
import requests
import streamlit as st


@st.cache_data(ttl=21600, show_spinner=False)
def obtener_serie_ipc(token: str | None = None, region: str = "Pampeana", desde_periodo: int = 202401) -> pd.DataFrame:
    if not token:
        try:
            if "indec" in st.secrets:
                token = st.secrets["indec"].get("token")
                region = st.secrets["indec"].get("region", region)
        except Exception:
            token = None

    if not token:
        return pd.DataFrame(columns=["Periodo", "IPC"])

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    filas: list[dict] = []
    offset = 0

    try:
        while True:
            resp = requests.get(
                "https://api.indec.gob.ar/v1/ipc_nacional",
                headers=headers,
                params={
                    "select": "periodo,codigo,descripcion,tipo_de_indicador,region,valor",
                    "periodo": f"gte.{desde_periodo}",
                    "codigo": "eq.0",
                    "tipo_de_indicador": "eq.Indice",
                    "region": f"eq.{region}",
                    "order": "periodo.asc",
                    "limit": 1000,
                    "offset": offset,
                },
                timeout=20,
            )
            resp.raise_for_status()
            lote = resp.json()
            if not lote:
                break
            filas.extend(lote)
            if len(lote) < 1000:
                break
            offset += 1000
    except Exception:
        return pd.DataFrame(columns=["Periodo", "IPC"])

    if not filas:
        return pd.DataFrame(columns=["Periodo", "IPC"])

    df_ipc = pd.DataFrame(
        {
            "Periodo": pd.to_numeric([x.get("periodo") for x in filas], errors="coerce"),
            "IPC": pd.to_numeric([x.get("valor") for x in filas], errors="coerce"),
        }
    ).dropna()

    return df_ipc.drop_duplicates("Periodo").sort_values("Periodo").reset_index(drop=True)
