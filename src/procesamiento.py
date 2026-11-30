from __future__ import annotations

import re
import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, ORDEN_EDICIONES


def _tramo_a_numero(val) -> float:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return np.nan
    if isinstance(val, (int, float, np.number)):
        return float(val)
    s = str(val).strip().replace("$", "").replace(".", "").replace(",", ".")
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    if not nums:
        return np.nan
    return (nums[0] + nums[1]) / 2.0 if len(nums) >= 2 else nums[0]


def _es_si(serie: pd.Series) -> pd.Series:
    num = pd.to_numeric(serie, errors="coerce")
    txt = serie.astype(str).str.strip().str.lower()
    si_txt = txt.isin({"si", "sí", "s", "1", "true", "verdadero"}) | (
        txt.str.match(r"^\d+$") & (txt != "0")
    )
    return pd.Series(np.where(num.notna(), (num > 0).astype(float), si_txt.astype(float)), index=serie.index)


def _es_no(serie: pd.Series) -> pd.Series:
    num = pd.to_numeric(serie, errors="coerce")
    txt = serie.astype(str).str.strip().str.lower()
    no_txt = txt.isin({"no", "n", "0", "false", "falso"})
    return pd.Series(np.where(num.notna(), (num == 0).astype(float), no_txt.astype(float)), index=serie.index)


def procesar_base_epres(df_raw: pd.DataFrame, df_ipc: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    if df_raw is None or df_raw.empty:
        return pd.DataFrame(), {"periodo_base_txt": "Sin base", "registros": 0}

    df = df_raw.copy()

    # 1. Edición
    col_ed = "Edicion" if "Edicion" in df.columns else ("Edicion_Cat" if "Edicion_Cat" in df.columns else None)
    df["Edicion_Cat"] = df[col_ed].astype(str).str.strip() if col_ed else "B-26"
    presentes = [e for e in ORDEN_EDICIONES if e in set(df["Edicion_Cat"].dropna())]
    extras = [e for e in df["Edicion_Cat"].dropna().unique() if e not in ORDEN_EDICIONES]
    orden_final = presentes + sorted(extras)
    df["Edicion_Cat"] = pd.Categorical(df["Edicion_Cat"], categories=orden_final, ordered=True)

    # 2. Filtros demográficos
    df["EdadEncIntervalo"] = (
        df["EdadEncIntervalo"].astype(str).str.strip() if "EdadEncIntervalo" in df.columns else "General"
    )
    df["s1p2_GeneroEnc"] = (
        df["s1p2_GeneroEnc"].astype(str).str.strip() if "s1p2_GeneroEnc" in df.columns else "General"
    )

    # 3. Ponderador
    df["PONDH"] = pd.to_numeric(df["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in df.columns else 1.0

    # 4. Ingresos nominales y deflactados por IPC
    ing_fam = (
        df["s4p14_IngresoFamiliar"].map(_tramo_a_numero)
        if "s4p14_IngresoFamiliar" in df.columns
        else pd.Series(np.nan, index=df.index)
    )
    ing_ind = (
        df["s4p15_IngresoIndividual"].map(_tramo_a_numero)
        if "s4p15_IngresoIndividual" in df.columns
        else pd.Series(np.nan, index=df.index)
    )

    factor_ipc = 1.0
    periodo_base_txt = str(orden_final[-1]) if orden_final else "Actual"
    if df_ipc is not None and not df_ipc.empty and {"Periodo", "IPC"}.issubset(df_ipc.columns):
        ipc_ord = df_ipc.sort_values("Periodo")
        ultimo_ipc = float(ipc_ord["IPC"].iloc[-1])
        primer_ipc = float(ipc_ord["IPC"].iloc[0])
        if primer_ipc > 0:
            factor_ipc = ultimo_ipc / primer_ipc
        periodo_base_txt = f"{periodo_base_txt} (IPC {int(ipc_ord['Periodo'].iloc[-1])})"

    df["Ing_Fam_Real"] = (ing_fam * factor_ipc).fillna(0.0)
    df["Ing_Ind_Real"] = (ing_ind * factor_ipc).fillna(0.0)

    # 5. Indicador 1: Vulnerabilidad económica (0–8) según hoja "Indicadores"
    cols_ayuda = [
        "s4p2_PlanNacional",
        "s4p2_PlanProvincial",
        "s4p2_PlanMunicipal",
        "s4p2_PlanOtro",
        "s4p2_AyudaAllegados",
    ]
    vuln = pd.Series(0.0, index=df.index)
    for c in cols_ayuda:
        if c in df.columns:
            vuln += _es_si(df[c])

    if "s4p4_CapacidadAhorro_no les alcanza y tienen dificultades" in df.columns:
        vuln += _es_si(df["s4p4_CapacidadAhorro_no les alcanza y tienen dificultades"])
    elif "s4p4_CapacidadAhorro" in df.columns:
        vuln += df["s4p4_CapacidadAhorro"].astype(str).str.lower().str.contains("no les alcanza", na=False).astype(float)

    if "s4p5_Hambre" in df.columns:
        vuln += 2.0 * _es_si(df["s4p5_Hambre"])

    df["Vuln_Eco_Pond"] = vuln.clip(0, ESCALA_VULNERABILIDAD)

    # 6. Indicador 2: Solvencia del hogar (0–16) según hoja "Indicadores"
    cols_posesiones = [
        "s4p10_TV",
        "s4p10_Lavarropas",
        "s4p10_Lavavajillas",
        "s4p10_Microondas",
        "s4p10_Aire",
        "s4p10_Freezer",
        "s4p10_Alarma",
        "s4p10_Internet",
        "s4p10_motoElectrica",
        "s4p10_autoElectrico",
        "s4p10_monoElectrico",
        "s4p11_Auto",
        "s4p13_personalDomestico",
    ]
    cols_no_crisis = [
        "s4p3_Descapitalización",
        "s4p3_Refinanciamiento",
        "s4p3_Endeudamiento",
    ]
    solv = pd.Series(0.0, index=df.index)
    for c in cols_posesiones:
        if c in df.columns:
            solv += _es_si(df[c])
    for c in cols_no_crisis:
        if c in df.columns:
            solv += _es_no(df[c])

    df["Solvencia_Pond"] = solv.clip(0, ESCALA_SOLVENCIA)

    # 7. Estratos de solvencia (sobre escala 0–16)
    df["Estrato_Solvencia"] = pd.cut(
        df["Solvencia_Pond"],
        bins=[-0.01, 6.0, 11.0, float(ESCALA_SOLVENCIA) + 0.01],
        labels=[
            "Solvencia baja (0–6)",
            "Solvencia media (7–11)",
            f"Solvencia alta (12–{ESCALA_SOLVENCIA})",
        ],
    ).astype(str)

    meta = {
        "periodo_base_txt": periodo_base_txt,
        "factor_ipc": factor_ipc,
        "registros": len(df),
        "ediciones": orden_final,
    }
    return df, meta
