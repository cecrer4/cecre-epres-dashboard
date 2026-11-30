from __future__ import annotations

import re
import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, ORDEN_EDICIONES


def _col(df: pd.DataFrame, candidatos: list[str]) -> str | None:
    for c in candidatos:
        if c in df.columns:
            return c
    return None


def _tramo_a_numero(val) -> float:
    """Convierte valores numéricos o rangos textuales de ingreso a punto medio numérico."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return np.nan
    if isinstance(val, (int, float, np.number)):
        return float(val)

    s = str(val).strip().replace("$", "").replace(".", "").replace(",", ".")
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    if not nums:
        return np.nan
    if len(nums) >= 2:
        return (nums[0] + nums[1]) / 2.0
    return nums[0]


def _a_binario_si(serie: pd.Series) -> pd.Series:
    """Convierte respuestas tipo 'Sí'/'No' o 1/0 a 1.0 / 0.0."""
    num = pd.to_numeric(serie, errors="coerce")
    txt = serie.astype(str).str.strip().str.lower()
    es_si = txt.isin({"si", "sí", "s", "1", "true", "verdadero"})
    return np.where(num.notna(), (num > 0).astype(float), es_si.astype(float))


def procesar_base_epres(df_raw: pd.DataFrame, df_ipc: pd.DataFrame | None = None) -> tuple[pd.DataFrame, dict]:
    if df_raw is None or df_raw.empty:
        return pd.DataFrame(), {"periodo_base_txt": "Sin base", "registros": 0}

    df = df_raw.copy()

    # 1. Edición
    col_ed = _col(df, ["Edicion_Cat", "Edicion", "edicion", "Periodo", "periodo", "Ola"])
    df["Edicion_Cat"] = df[col_ed].astype(str).str.strip() if col_ed else "B-26"
    presentes = [e for e in ORDEN_EDICIONES if e in set(df["Edicion_Cat"].dropna())]
    extras = [e for e in df["Edicion_Cat"].dropna().unique() if e not in ORDEN_EDICIONES]
    orden_final = presentes + sorted(extras)
    df["Edicion_Cat"] = pd.Categorical(df["Edicion_Cat"], categories=orden_final, ordered=True)

    # 2. Ponderador
    col_pond = _col(df, ["PONDH", "pondh", "PONDIH", "ponderador", "Peso", "peso"])
    df["PONDH"] = pd.to_numeric(df[col_pond], errors="coerce").fillna(1.0) if col_pond else 1.0

    # 3. Ingreso familiar e individual (tramos o numéricos) + ajuste por IPC
    col_ing_fam = _col(
        df,
        [
            "s4p14_IngresoFamiliar",
            "Ing_Fam_Real",
            "Ing_Fam_Med_Pond",
            "Ingreso_Familiar",
            "ing_fam",
        ],
    )
    if col_ing_fam:
        ing_fam = df[col_ing_fam].map(_tramo_a_numero)
    else:
        ing_fam = pd.Series(np.nan, index=df.index)

    col_ing_ind = _col(df, ["s4p15_IngresoIndividual", "Ing_Ind_Real", "Ingreso_Individual"])
    if col_ing_ind:
        ing_ind = df[col_ing_ind].map(_tramo_a_numero)
    else:
        ing_ind = pd.Series(np.nan, index=df.index)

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

    # 4. Vulnerabilidad económica (variables de crisis + hambre ponderado x2, escala 0–8)
    col_vuln_calc = _col(df, ["Vuln_Eco_Pond", "Indice_Vulnerabilidad", "Vulnerabilidad_Economica"])
    if col_vuln_calc:
        df["Vuln_Eco_Pond"] = pd.to_numeric(df[col_vuln_calc], errors="coerce").clip(0, ESCALA_VULNERABILIDAD)
    else:
        cols_crisis = [
            c
            for c in [
                "s4p3_Descapitalización",
                "s4p3_Descapitalizacion",
                "s4p3_Refinanciamiento",
                "s4p3_Endeudamiento",
            ]
            if c in df.columns
        ]
        col_hambre = _col(df, ["s4p5_Hambre", "Hambre"])

        score_crisis = pd.Series(0.0, index=df.index)
        for c in cols_crisis:
            score_crisis = score_crisis + _a_binario_si(df[c])
        if col_hambre:
            score_crisis = score_crisis + 2.0 * _a_binario_si(df[col_hambre])

        max_posible = max(len(cols_crisis) + (2.0 if col_hambre else 0.0), 1.0)
        df["Vuln_Eco_Pond"] = ((score_crisis / max_posible) * ESCALA_VULNERABILIDAD).clip(
            0, ESCALA_VULNERABILIDAD
        )

    # 5. Índice de Solvencia del Hogar (escala 0–16)
    col_solv = _col(df, ["Solvencia_Pond", "Indice_Solvencia", "Solvencia_Hogar", "Solvencia"])
    if col_solv:
        solv = pd.to_numeric(df[col_solv], errors="coerce")
        max_obs = solv.max()
        if pd.notna(max_obs) and max_obs > 0 and max_obs <= 13.0 and ESCALA_SOLVENCIA == 16:
            solv = solv * (16.0 / 13.0)
        df["Solvencia_Pond"] = solv.clip(0, ESCALA_SOLVENCIA)
    else:
        # Complemento escalado a 0–16 cuando no viene precalculada la columna de solvencia
        df["Solvencia_Pond"] = (
            (1.0 - (df["Vuln_Eco_Pond"] / max(ESCALA_VULNERABILIDAD, 1))) * ESCALA_SOLVENCIA
        ).clip(0, ESCALA_SOLVENCIA)

    # 6. Estratos de solvencia (sobre escala 0–16)
    col_estrato = _col(df, ["Estrato_Solvencia", "Nivel_Solvencia", "Estrato"])
    if col_estrato:
        df["Estrato_Solvencia"] = df[col_estrato].astype(str)
    else:
        df["Estrato_Solvencia"] = pd.cut(
            df["Solvencia_Pond"],
            bins=[-0.01, 6.0, 11.0, float(ESCALA_SOLVENCIA) + 0.01],
            labels=[
                "Solvencia baja (0–6)",
                "Solvencia media (7–11)",
                f"Solvencia alta (12–{ESCALA_SOLVENCIA})",
            ],
        ).astype(str)

    if "Tramo_Etario" not in df.columns:
        df["Tramo_Etario"] = "General"
    if "s4p8_Clase" not in df.columns:
        df["s4p8_Clase"] = "Media"

    meta = {
        "periodo_base_txt": periodo_base_txt,
        "factor_ipc": factor_ipc,
        "registros": len(df),
        "ediciones": orden_final,
    }
    return df, meta
