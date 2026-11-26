import pandas as pd
import requests
import streamlit as st


@st.cache_data(ttl=21600, show_spinner="Actualizando serie IPC desde API-INDEC...")
def obtener_serie_ipc() -> pd.DataFrame:
    token = st.secrets["indec"]["token"]
    region = st.secrets["indec"].get("region", "Pampeana")
    url = "https://api.indec.gob.ar/v1/ipc_nacional"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    filas = []
    offset = 0
    limit = 1000

    try:
        while True:
            params = {
                "select": "periodo,codigo,descripcion,tipo_de_indicador,region,valor",
                "periodo": "gte.202401",
                "codigo": "eq.0",
                "tipo_de_indicador": "eq.Indice",
                "region": f"eq.{region}",
                "order": "periodo.asc",
                "limit": limit,
                "offset": offset,
            }
            resp = requests.get(url, headers=headers, params=params, timeout=20)
            resp.raise_for_status()
            lote = resp.json()
            if not lote:
                break
            filas.extend(lote)
            if len(lote) < limit:
                break
            offset += limit

        if not filas:
            return pd.DataFrame(columns=["Periodo", "IPC"])

        df_api = pd.DataFrame(filas)
        return (
            pd.DataFrame({
                "Periodo": pd.to_numeric(df_api["periodo"], errors="coerce"),
                "IPC": pd.to_numeric(df_api["valor"], errors="coerce"),
            })
            .dropna()
            .drop_duplicates("Periodo")
            .sort_values("Periodo")
            .reset_index(drop=True)
        )
    except Exception:
        return pd.DataFrame(columns=["Periodo", "IPC"])
