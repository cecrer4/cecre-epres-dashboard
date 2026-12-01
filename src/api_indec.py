from __future__ import annotations

import os
import pandas as pd
import requests

INDEC_BASE_URL = "https://api.indec.gob.ar/v1"


def _resolver_token(token: str | None = None) -> str:
    candidato = (
        token
        or os.environ.get("INDEC_TOKEN")
        or os.environ.get("INDEC_API_TOKEN")
        or ""
    )
    if not str(candidato).strip():
        try:
            import streamlit as st

            if "indec" in st.secrets and st.secrets["indec"].get("token"):
                candidato = str(st.secrets["indec"]["token"])
            elif "INDEC_TOKEN" in st.secrets:
                candidato = str(st.secrets["INDEC_TOKEN"])
        except Exception:
            pass

    limpio = str(candidato).strip().removeprefix("Bearer ").strip()
    if not limpio:
        raise ValueError(
            "Falta el token del INDEC (pasá token=..., definí INDEC_TOKEN en el entorno o configurá [indec].token en Secrets)."
        )
    return limpio


def obtener_serie_ipc(
    region: str = "Pampeana",
    clasificador: str = "IPC",
    nivel: str = "Nivel General",
    codigo: str = "0",
    tipo_de_indicador: str = "Indice",
    token: str | None = None,
    page_size: int = 1000,
    timeout: int = 30,
) -> pd.DataFrame:
    """
    Descarga desde /ipc_nacional únicamente las filas de número índice
    (tipo_de_indicador == 'Indice') del Nivel General para la región indicada.
    """
    clean_token = _resolver_token(token=token)
    headers = {
        "Authorization": f"Bearer {clean_token}",
        "Accept": "application/json",
    }
    url = f"{INDEC_BASE_URL}/ipc_nacional"

    all_rows: list[dict] = []
    offset = 0

    while True:
        params = {
            "clasificador": f"eq.{clasificador}",
            "nivel": f"eq.{nivel}",
            "codigo": f"eq.{codigo}",
            "tipo_de_indicador": f"eq.{tipo_de_indicador}",
            "region": f"eq.{region}",
            "order": "periodo.asc",
            "limit": page_size,
            "offset": offset,
        }
        resp = requests.get(url, headers=headers, params=params, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()
        rows = (
            payload
            if isinstance(payload, list)
            else payload.get("data") or payload.get("results") or []
        )
        if not rows:
            break

        all_rows.extend(rows)
        if len(rows) < page_size:
            break
        offset += page_size

    if not all_rows:
        raise RuntimeError(
            f"La API del INDEC no devolvió registros de IPC para region='{region}', "
            f"nivel='{nivel}', tipo_de_indicador='{tipo_de_indicador}'."
        )

    df = pd.DataFrame(all_rows)

    df = df[
        (df["nivel"].astype(str).str.strip() == nivel)
        & (df["codigo"].astype(str).str.strip() == str(codigo))
        & (df["tipo_de_indicador"].astype(str).str.strip() == tipo_de_indicador)
        & (df["region"].astype(str).str.strip() == region)
    ].copy()

    df["periodo"] = df["periodo"].astype(str).str.strip()
    df["ipc"] = pd.to_numeric(df["valor"], errors="coerce")
    df = df.dropna(subset=["periodo", "ipc"])
    df = df[df["ipc"] >= 100.0].copy()

    df = (
        df.sort_values("periodo")
        .drop_duplicates(subset=["periodo"], keep="last")
        .reset_index(drop=True)
    )
    return df[["periodo", "ipc", "region", "nivel", "codigo", "tipo_de_indicador"]]
