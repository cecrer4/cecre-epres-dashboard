from __future__ import annotations

import os
import pandas as pd
import requests


SERIES_IPC_REGION = {
    "Nacional": "148.3_INIVELNAL_D_26_0_26",
    "GBA": "148.3_INIVELGBA_D_26_0_25",
    "Pampeana": "148.3_INIVELPAM_D_26_0_25",
    "Noroeste": "148.3_INIVELNOA_D_26_0_25",
    "Noreste": "148.3_INIVELNEA_D_26_0_25",
    "Cuyo": "148.3_INIVELCUY_D_26_0_25",
    "Patagonia": "148.3_INIVELPAT_D_26_0_25",
}


def _resolver_token(token: str | None = None) -> str | None:
    if token and str(token).strip():
        return str(token).strip()

    for nombre_env in ("INDEC_TOKEN", "INDEC_API_TOKEN", "API_INDEC_TOKEN", "DATOS_GOB_AR_TOKEN"):
        val = os.getenv(nombre_env)
        if val and str(val).strip():
            return str(val).strip()

    try:
        import streamlit as st

        if "indec" in st.secrets:
            sec_indec = st.secrets["indec"]
            for clave in ("token", "api_token", "api_key", "authorization"):
                if sec_indec.get(clave):
                    return str(sec_indec[clave]).strip()
        for clave_top in ("INDEC_TOKEN", "INDEC_API_TOKEN", "API_INDEC_TOKEN"):
            if clave_top in st.secrets and st.secrets[clave_top]:
                return str(st.secrets[clave_top]).strip()
    except Exception:
        pass

    return None


def _resolver_serie_id(region: str = "Pampeana", serie_id: str | None = None) -> str:
    if serie_id and str(serie_id).strip():
        return str(serie_id).strip()

    for env_name in ("INDEC_SERIE_ID", "SERIE_IPC_ID"):
        val = os.getenv(env_name)
        if val and str(val).strip():
            return str(val).strip()

    try:
        import streamlit as st

        if "indec" in st.secrets and st.secrets["indec"].get("serie_id"):
            return str(st.secrets["indec"]["serie_id"]).strip()
    except Exception:
        pass

    return SERIES_IPC_REGION.get(region, SERIES_IPC_REGION["Pampeana"])


def obtener_serie_ipc(
    token: str | None = None,
    region: str = "Pampeana",
    serie_id: str | None = None,
) -> pd.DataFrame:
    """
    Obtiene la serie mensual del IPC Nivel General (Región Pampeana - INDEC)
    desde la API oficial de series de tiempo de datos.gob.ar usando el token JWT.
    """
    token_final = _resolver_token(token)
    serie_final = _resolver_serie_id(region=region, serie_id=serie_id)

    url = "https://apis.datos.gob.ar/series/api/series/"
    params = {
        "ids": serie_final,
        "limit": 5000,
    }

    intentos_headers: list[dict[str, str]] = []
    if token_final:
        limpio = token_final.strip()
        if limpio.lower().startswith(("bearer ", "apikey ")):
            intentos_headers.append({"Authorization": limpio})
        else:
            intentos_headers.append({"Authorization": f"Bearer {limpio}"})
            intentos_headers.append({"Authorization": limpio})
    else:
        intentos_headers.append({})

    ultimo_error: Exception | None = None
    for headers in intentos_headers:
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=20)
            if resp.status_code >= 400:
                detalle = resp.text[:300].replace("\n", " ")
                raise RuntimeError(
                    f"Error HTTP {resp.status_code} al consultar la serie '{serie_final}' "
                    f"en apis.datos.gob.ar. Respuesta: {detalle}"
                )
            payload = resp.json()
            filas = payload.get("data", [])
            if not filas:
                raise RuntimeError(f"La API no devolvió filas para la serie '{serie_final}'.")

            df_api = pd.DataFrame(filas, columns=["fecha", "ipc"])
            df_api["periodo"] = pd.to_datetime(df_api["fecha"], errors="coerce").dt.strftime("%Y%m")
            df_api["ipc"] = pd.to_numeric(df_api["ipc"], errors="coerce")
            df_api = df_api.dropna(subset=["periodo", "ipc"])
            df_api = df_api[df_api["periodo"].str.len() == 6]
            df_api = df_api.drop_duplicates("periodo").sort_values("periodo").reset_index(drop=True)

            if df_api.empty:
                raise RuntimeError("No se pudieron normalizar filas válidas de IPC desde la API.")

            return df_api[["periodo", "ipc"]]
        except Exception as exc:
            ultimo_error = exc

    raise RuntimeError(str(ultimo_error)) from ultimo_error
