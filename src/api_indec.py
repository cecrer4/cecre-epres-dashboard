from __future__ import annotations

import os
import pandas as pd
import requests

INDEC_BASE_URL = "https://api.indec.gob.ar/v1"


def _get_headers() -> dict[str, str]:
    raw_token = os.environ.get("INDEC_TOKEN", "").strip()
    if not raw_token:
        raise ValueError("Falta la variable de entorno INDEC_TOKEN.")
    token = raw_token.removeprefix("Bearer ").strip()
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }


def obtener_serie_ipc(
    region: str = "Pampeana",
    clasificador: str = "IPC",
    nivel: str = "Nivel General",
    codigo: str = "0",
    tipo_de_indicador: str = "Indice",
    page_size: int = 1000,
    timeout: int = 30,
) -> pd.DataFrame:
    """
    Descarga desde /ipc_nacional únicamente las filas de número índice
    (tipo_de_indicador == 'Indice') del Nivel General para la región indicada.
    Devuelve columnas ['periodo', 'ipc', 'region', 'nivel', 'codigo', 'tipo_de_indicador'].
    """
    url = f"{INDEC_BASE_URL}/ipc_nacional"
    headers = _get_headers()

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

    # Un número índice base Dic 2016 = 100 en 2024-2026 está >= 100
    df = df[df["ipc"] >= 100.0].copy()

    df = (
        df.sort_values("periodo")
        .drop_duplicates(subset=["periodo"], keep="last")
        .reset_index(drop=True)
    )
    return df[["periodo", "ipc", "region", "nivel", "codigo", "tipo_de_indicador"]]


def obtener_diccionario_ipc(region: str = "Pampeana") -> dict[str, float]:
    """Devuelve {periodo_yyyymm: valor_indice} ordenado cronológicamente."""
    df_ipc = obtener_serie_ipc(region=region)
    return dict(zip(df_ipc["periodo"], df_ipc["ipc"]))
