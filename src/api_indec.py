from __future__ import annotations

import os
from typing import Any

import pandas as pd
import requests
import streamlit as st

BASE_URL_INDEC = "https://api.indec.gob.ar/v1"
ENDPOINT_IPC = "/ipc_nacional"


def _resolver_token(token: str | None = None) -> str:
    if token and str(token).strip():
        raw = str(token).strip()
        return raw[7:].strip() if raw.lower().startswith("bearer ") else raw

    for env_name in ("INDEC_TOKEN", "INDEC_API_TOKEN", "API_INDEC_TOKEN", "DATOS_GOB_AR_TOKEN"):
        val = os.getenv(env_name)
        if val and str(val).strip():
            raw = str(val).strip()
            return raw[7:].strip() if raw.lower().startswith("bearer ") else raw

    try:
        if "indec" in st.secrets:
            sec = st.secrets["indec"]
            for key in ("token", "api_token", "jwt", "authorization"):
                if sec.get(key):
                    raw = str(sec[key]).strip()
                    return raw[7:].strip() if raw.lower().startswith("bearer ") else raw
        for top_key in ("INDEC_TOKEN", "INDEC_API_TOKEN"):
            if top_key in st.secrets and st.secrets[top_key]:
                raw = str(st.secrets[top_key]).strip()
                return raw[7:].strip() if raw.lower().startswith("bearer ") else raw
    except Exception:
        pass

    raise RuntimeError(
        "No se encontró el JWT Token del INDEC. Configurá INDEC_TOKEN en GitHub Secrets / entorno "
        "o [indec] token en Streamlit Secrets."
    )


def _descargar_pagina_ipc(
    url: str,
    headers: dict[str, str],
    limit: int = 1000,
    offset: int = 0,
    periodo_desde: str | None = None,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "limit": min(limit, 1000),
        "offset": offset,
    }
    if periodo_desde:
        params["periodo"] = f"gte.{periodo_desde}"

    resp = requests.get(url, headers=headers, params=params, timeout=10)
    if resp.status_code >= 400:
        detalle = resp.text[:400].replace("\n", " ")
        raise RuntimeError(
            f"Error HTTP {resp.status_code} en {url} (offset={offset}). Respuesta: {detalle}"
        )

    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for clave in ("data", "results", "items", "rows"):
            if isinstance(data.get(clave), list):
                return data[clave]
    return []


def _seleccionar_columna(columnas: list[str], candidatos: list[str]) -> str | None:
    mapa_lower = {c.lower().strip(): c for c in columnas}
    for cand in candidatos:
        if cand.lower() in mapa_lower:
            return mapa_lower[cand.lower()]
    for c in columnas:
        low = c.lower()
        if any(cand.lower() in low for cand in candidatos):
            return c
    return None


def _filtrar_region_si_aplica(df: pd.DataFrame, region: str) -> pd.DataFrame:
    if df.empty or not region:
        return df

    cols_region = [
        c
        for c in df.columns
        if any(
            k in c.lower()
            for k in ("region", "región", "ambito", "ámbito", "jurisdiccion", "descripcion", "indicador")
        )
    ]
    if not cols_region:
        return df

    reg_low = region.strip().lower()
    for col in cols_region:
        mask_reg = df[col].astype(str).str.lower().str.contains(reg_low, na=False)
        if mask_reg.any():
            return df.loc[mask_reg].copy()

    mask_nac = df[cols_region[0]].astype(str).str.lower().str.contains("nacional|nivel general", na=False)
    if mask_nac.any():
        return df.loc[mask_nac].copy()

    return df


@st.cache_data(ttl=3600, show_spinner=False)
def _consultar_ipc_cacheado(
    jwt_token: str,
    region: str = "Pampeana",
    periodo_desde: str = "202401",
    max_paginas: int = 25,
) -> pd.DataFrame:
    url = f"{BASE_URL_INDEC}{ENDPOINT_IPC}"
    headers = {
        "Authorization": f"Bearer {jwt_token}",
        "Accept": "application/json",
    }

    filas_totales: list[dict[str, Any]] = []
    offset = 0
    page_size = 1000

    for _ in range(max_paginas):
        lote = _descargar_pagina_ipc(
            url=url,
            headers=headers,
            limit=page_size,
            offset=offset,
            periodo_desde=periodo_desde,
        )
        if not lote:
            break
        filas_totales.extend(lote)
        if len(lote) < page_size:
            break
        offset += page_size

    if not filas_totales:
        raise RuntimeError(
            f"El endpoint {url} no devolvió registros para período >= {periodo_desde}."
        )

    df_raw = pd.DataFrame(filas_totales)
    df_reg = _filtrar_region_si_aplica(df_raw, region=region)

    col_periodo = _seleccionar_columna(
        list(df_reg.columns),
        ["periodo", "Periodo", "mes_referencia", "fecha"],
    )
    col_valor = _seleccionar_columna(
        list(df_reg.columns),
        ["valor", "indice", "ipc", "indice_ipc", "numero_indice"],
    )

    if not col_periodo or not col_valor:
        raise RuntimeError(
            f"No se pudieron identificar columnas de período y valor en /ipc_nacional. "
            f"Columnas disponibles: {list(df_reg.columns)}"
        )

    out = pd.DataFrame(
        {
            "periodo": (
                df_reg[col_periodo]
                .astype(str)
                .str.replace("-", "", regex=False)
                .str.replace("/", "", regex=False)
                .str.strip()
                .str.slice(0, 6)
            ),
            "ipc": pd.to_numeric(
                df_reg[col_valor].astype(str).str.replace(",", ".", regex=False).str.strip(),
                errors="coerce",
            ),
        }
    )

    out = out.dropna(subset=["periodo", "ipc"])
    out = out[out["periodo"].str.match(r"^\d{6}$")]
    out = out.sort_values("periodo").drop_duplicates("periodo", keep="last").reset_index(drop=True)

    if out.empty:
        raise RuntimeError(
            f"La respuesta de /ipc_nacional no contiene filas numéricas válidas en '{col_valor}'."
        )

    return out[["periodo", "ipc"]]


def obtener_serie_ipc(
    token: str | None = None,
    region: str = "Pampeana",
    periodo_desde: str = "202401",
) -> pd.DataFrame:
    jwt_token = _resolver_token(token)
    return _consultar_ipc_cacheado(
        jwt_token=jwt_token,
        region=region,
        periodo_desde=periodo_desde,
    )
