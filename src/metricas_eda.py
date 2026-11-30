from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD


def _promedio_ponderado(grupo: pd.DataFrame, col_valor: str, col_peso: str = "PONDH") -> float:
    w = pd.to_numeric(grupo[col_peso], errors="coerce").fillna(0.0)
    v = pd.to_numeric(grupo[col_valor], errors="coerce")
    mask = v.notna() & (w > 0)
    if not mask.any() or w[mask].sum() == 0:
        return float(v.mean()) if v.notna().any() else np.nan
    return float(np.average(v[mask], weights=w[mask]))


def construir_tabulado(df: pd.DataFrame, col_grupo: str = "Edicion_Cat", observed: bool = True) -> pd.DataFrame:
    if df is None or df.empty or col_grupo not in df.columns:
        return pd.DataFrame()

    filas = []
    for clave, g in df.groupby(col_grupo, observed=observed):
        if g.empty:
            continue
        filas.append(
            {
                col_grupo: str(clave),
                "Hogares_Pond": float(pd.to_numeric(g["PONDH"], errors="coerce").fillna(1.0).sum()),
                "Ing_Fam_Med_Pond": float(pd.to_numeric(g["Ing_Fam_Real"], errors="coerce").median()),
                "Solvencia_Pond": _promedio_ponderado(g, "Solvencia_Pond"),
                "Vuln_Eco_Pond": _promedio_ponderado(g, "Vuln_Eco_Pond"),
            }
        )
    return pd.DataFrame(filas)


def distribucion_niveles_por_edicion(df: pd.DataFrame, col_nivel: str = "Estrato_Solvencia") -> pd.DataFrame:
    if df is None or df.empty or col_nivel not in df.columns:
        return pd.DataFrame()

    tmp = df.copy()
    tmp["_peso"] = pd.to_numeric(tmp["PONDH"], errors="coerce").fillna(1.0)
    piv = tmp.pivot_table(
        index="Edicion_Cat",
        columns=col_nivel,
        values="_peso",
        aggfunc="sum",
        fill_value=0.0,
        observed=False,
    )
    totales = piv.sum(axis=1).replace(0, np.nan)
    pct = piv.div(totales, axis=0) * 100.0
    return pct.reset_index()


def auditar_no_respuesta(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Variable", "Nulos", "Pct_Nulos"])
    total = len(df)
    filas = []
    for c in df.columns:
        nulos = int(df[c].isna().sum())
        filas.append(
            {
                "Variable": c,
                "Nulos": nulos,
                "Pct_Nulos": round((nulos / total) * 100.0, 2) if total > 0 else 0.0,
            }
        )
    return pd.DataFrame(filas).sort_values("Nulos", ascending=False)


def resumen_solvencia_informe(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {
            "escala_max": ESCALA_SOLVENCIA,
            "escala_vuln": ESCALA_VULNERABILIDAD,
            "ed_actual": "B-26",
            "ed_anterior": "A-24",
            "solv_actual": 0.0,
            "solv_anterior": 0.0,
            "pct_media_alta": 0.0,
            "pct_media": 0.0,
            "pct_alta": 0.0,
        }

    tab = construir_tabulado(df, "Edicion_Cat", observed=True)
    ed_actual = str(tab["Edicion_Cat"].iloc[-1]) if not tab.empty else "B-26"
    ed_anterior = str(tab["Edicion_Cat"].iloc[0]) if not tab.empty else "A-24"
    solv_actual = float(tab["Solvencia_Pond"].iloc[-1]) if not tab.empty else 0.0
    solv_anterior = float(tab["Solvencia_Pond"].iloc[0]) if not tab.empty else 0.0

    g_act = df[df["Edicion_Cat"].astype(str) == ed_actual]
    if g_act.empty:
        g_act = df
    pesos = pd.to_numeric(g_act["PONDH"], errors="coerce").fillna(1.0)
    tot = pesos.sum() if pesos.sum() > 0 else 1.0
    estratos = g_act["Estrato_Solvencia"].astype(str)

    pct_media = float(pesos[estratos.str.contains("media", case=False, na=False)].sum() / tot * 100.0)
    pct_alta = float(pesos[estratos.str.contains("alta", case=False, na=False)].sum() / tot * 100.0)
    pct_media_alta = pct_media + pct_alta

    return {
        "escala_max": ESCALA_SOLVENCIA,
        "escala_vuln": ESCALA_VULNERABILIDAD,
        "ed_actual": ed_actual,
        "ed_anterior": ed_anterior,
        "solv_actual": solv_actual,
        "solv_anterior": solv_anterior,
        "pct_media_alta": pct_media_alta,
        "pct_media": pct_media,
        "pct_alta": pct_alta,
    }
