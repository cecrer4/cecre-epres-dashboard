import numpy as np
import pandas as pd
from src.config import ESTRES_MAP, FUENTES_MAP


def media_ponderada(sub_df: pd.DataFrame, col_valor: str, col_peso: str = "PONDH") -> float:
    v = sub_df[[col_valor, col_peso]].dropna()
    v = v[v[col_peso] > 0]
    return float(np.average(v[col_valor], weights=v[col_peso])) if len(v) else np.nan


def mediana_ponderada(sub_df: pd.DataFrame, col_valor: str, col_peso: str = "PONDH") -> float:
    v = sub_df[[col_valor, col_peso]].dropna()
    v = v[v[col_peso] > 0].sort_values(col_valor)
    if len(v) == 0:
        return np.nan
    peso_acum = v[col_peso].cumsum()
    corte = v[col_peso].sum() / 2.0
    return float(v.loc[peso_acum >= corte, col_valor].iloc[0])


def pct_si_ponderado(sub_df: pd.DataFrame, col_binaria: str, col_peso: str = "PONDH") -> float:
    s = sub_df[col_binaria].astype(str).str.strip().str.lower()
    valid = sub_df[s.isin(["sí", "si", "no"])].copy()
    if len(valid) == 0:
        return np.nan
    is_si = valid[col_binaria].astype(str).str.strip().str.lower().isin(["sí", "si"]).astype(float)
    return float(np.average(is_si, weights=valid[col_peso]) * 100)


def construir_tabulado(data: pd.DataFrame, col_corte: str, observed: bool = False) -> pd.DataFrame:
    filas = []
    for grupo, sub in data.groupby(col_corte, observed=observed):
        if len(sub) == 0:
            continue
        n_tot = len(sub)
        n_val = sub["IngresoFam_Real"].notna().sum()
        filas.append({
            col_corte: str(grupo),
            "N_casos": n_tot,
            "N_validos_IngFam": n_val,
            "Pct_Nc_IngFam": round((n_tot - n_val) / n_tot * 100, 1),
            "Vuln_Eco_Pond": media_ponderada(sub, "Ind_Vulnerabilidad_Eco", "PONDH"),
            "Solvencia_Pond": media_ponderada(sub, "Ind_Solvencia_Hogar", "PONDH"),
            "Ing_Fam_Med_Pond": mediana_ponderada(sub, "IngresoFam_Real", "PONDH"),
            "Ing_Ind_Med_Pond": mediana_ponderada(sub, "IngresoInd_Real", "PONDPGE"),
        })
    return pd.DataFrame(filas)


def distribucion_niveles_por_edicion(data: pd.DataFrame, col_cat: str) -> pd.DataFrame:
    filas = []
    for ed, sub in data.groupby("Edicion_Cat", observed=True):
        v = sub[[col_cat, "PONDH"]].dropna()
        tot_w = v["PONDH"].sum()
        fila = {"Edicion": str(ed)}
        for cat in sub[col_cat].cat.categories:
            w_cat = v.loc[v[col_cat] == cat, "PONDH"].sum()
            fila[str(cat)] = round((w_cat / tot_w * 100), 1) if tot_w > 0 else np.nan
        filas.append(fila)
    return pd.DataFrame(filas)


def calcular_fuentes_y_ajuste(data: pd.DataFrame, edicion_filtro: str | None = None):
    sub = data if not edicion_filtro or edicion_filtro == "Todas" else data[data["Edicion"] == edicion_filtro]

    df_fuentes = pd.DataFrame([
        {"Fuente": etiq, "Porcentaje": pct_si_ponderado(sub, col, "PONDH")}
        for col, etiq in FUENTES_MAP.items()
    ]).sort_values("Porcentaje", ascending=True)

    df_ajuste = pd.DataFrame([
        {"Estrategia": etiq, "Porcentaje": pct_si_ponderado(sub, col, "PONDH")}
        for col, etiq in ESTRES_MAP.items()
    ]).sort_values("Porcentaje", ascending=True)

    df_fuentes_evol = pd.DataFrame([
        {"Edicion": str(ed), **{etiq: pct_si_ponderado(g, col, "PONDH") for col, etiq in FUENTES_MAP.items()}}
        for ed, g in data.groupby("Edicion_Cat", observed=True)
    ])

    df_ajuste_evol = pd.DataFrame([
        {"Edicion": str(ed), **{etiq: pct_si_ponderado(g, col, "PONDH") for col, etiq in ESTRES_MAP.items()}}
        for ed, g in data.groupby("Edicion_Cat", observed=True)
    ])

    return df_fuentes, df_ajuste, df_fuentes_evol, df_ajuste_evol


def auditar_no_respuesta(data: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for col in data.columns:
        if col in ["Edicion_Cat", "Tramo_Etario", "Nivel_Vulnerabilidad", "Nivel_Solvencia"]:
            continue
        n_na = int(data[col].isna().sum())
        n_nc = int(data[col].astype(str).str.strip().str.lower().isin(["nc", "ns/nc", "no contesta"]).sum())
        filas.append({
            "Variable": col,
            "Validos": len(data) - (n_na + n_nc),
            "Nulos": n_na,
            "Nc": n_nc,
            "Pct_NoDisponible": round((n_na + n_nc) / len(data) * 100, 2) if len(data) else 0.0,
        })
    return pd.DataFrame(filas).sort_values("Pct_NoDisponible", ascending=False)
