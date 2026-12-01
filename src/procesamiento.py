from __future__ import annotations

import re
import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD

ORDEN_EDICIONES = ["A-24", "B-24", "C-25", "D-25", "A-26", "B-26"]

MES_CAMPO_EDICION = {
    "A-24": "202404",
    "B-24": "202408",
    "C-25": "202504",
    "D-25": "202510",
    "A-26": "202602",
    "B-26": "202608",
}

PERIODO_BASE_CONSTANTE = "202610"


def _es_afirmativo(serie: pd.Series) -> pd.Series:
    return (
        serie.astype(str)
        .str.strip()
        .str.lower()
        .isin({"si", "sí", "s", "1", "true", "yes"})
    )


def _es_negativo(serie: pd.Series) -> pd.Series:
    return (
        serie.astype(str)
        .str.strip()
        .str.lower()
        .isin({"no", "n", "0", "false"})
    )


def imputar_tramo_ingreso(serie: pd.Series) -> pd.Series:
    def _parsear(val) -> float:
        if val is None or pd.isna(val):
            return np.nan
        if isinstance(val, (int, float, np.number)):
            return float(val)
        txt = str(val).strip()
        if not txt or txt.lower() in {"nc", "ns/nc", "nan", "none", "no contesta", "no sabe"}:
            return np.nan
        if "sin ingreso" in txt.lower():
            return 0.0

        limpio = txt.replace(".", "").replace(",", ".")
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", limpio)]
        if not nums:
            return np.nan

        low = txt.lower()
        if "menos de" in low or "hasta" in low or "<" in low:
            return 0.5 * nums[0]
        if "más de" in low or "mas de" in low or ">" in low or "o más" in low or "o mas" in low:
            return 1.25 * nums[-1]
        if len(nums) >= 2:
            return 0.5 * (nums[0] + nums[1])
        return nums[0]

    return serie.map(_parsear)


def deflactar_ingresos_constantes(df: pd.DataFrame, df_ipc: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if df_ipc is None or df_ipc.empty:
        raise RuntimeError("La serie del IPC está vacía: no se pueden expresar los ingresos en precios constantes.")

    serie_ipc = (
        df_ipc.assign(periodo=df_ipc["periodo"].astype(str).str.strip())
        .dropna(subset=["ipc"])
        .drop_duplicates("periodo")
        .sort_values("periodo")
        .set_index("periodo")["ipc"]
        .astype(float)
    )

    if PERIODO_BASE_CONSTANTE in serie_ipc.index:
        periodo_base_cod = PERIODO_BASE_CONSTANTE
        periodo_base_txt = "Octubre 2026 (202610)"
    else:
        periodo_base_cod = str(serie_ipc.index.max())
        periodo_base_txt = f"Último disponible ({periodo_base_cod})"

    ipc_base = float(serie_ipc.loc[periodo_base_cod])
    if ipc_base <= 0:
        raise RuntimeError(f"El índice IPC base ({ipc_base}) en '{periodo_base_cod}' no es válido.")

    out = df.copy()
    ediciones_en_base = sorted(out["Edicion_Cat"].dropna().astype(str).unique().tolist())
    ediciones_sin_mes = [e for e in ediciones_en_base if e not in MES_CAMPO_EDICION]
    if ediciones_sin_mes:
        raise RuntimeError(
            f"Ediciones sin mes de campo asignado en MES_CAMPO_EDICION: {ediciones_sin_mes}."
        )

    out["_periodo_campo"] = out["Edicion_Cat"].astype(str).map(MES_CAMPO_EDICION)
    out["_ipc_edicion"] = out["_periodo_campo"].map(serie_ipc)

    ediciones_con_fallback: list[str] = []
    if out["_ipc_edicion"].isna().any():
        for idx, fila in out[out["_ipc_edicion"].isna()].iterrows():
            ed = str(fila["Edicion_Cat"])
            per = str(fila["_periodo_campo"])
            anteriores = [p for p in serie_ipc.index if str(p) <= per]
            per_usado = str(anteriores[-1]) if anteriores else str(serie_ipc.index.max())
            out.at[idx, "_ipc_edicion"] = float(serie_ipc.loc[per_usado])
            etiqueta = f"{ed}({per})->{per_usado}"
            if etiqueta not in ediciones_con_fallback:
                ediciones_con_fallback.append(etiqueta)

    out["_factor_deflactor"] = ipc_base / out["_ipc_edicion"].astype(float)
    out["Ing_Fam_Real"] = out["Ing_Fam_Nominal"] * out["_factor_deflactor"]
    out["Ing_Ind_Real"] = out["Ing_Ind_Nominal"] * out["_factor_deflactor"]

    meta_ipc = {
        "precios_constantes": True,
        "base_monetaria": periodo_base_txt,
        "ipc_base": ipc_base,
        "fuente_ipc": "IPC Región Pampeana - INDEC",
        "periodos_ipc_disponibles": list(serie_ipc.index),
        "ediciones_ipc_fallback": ediciones_con_fallback,
    }
    return out.drop(columns=["_periodo_campo", "_ipc_edicion", "_factor_deflactor"]), meta_ipc


def procesar_base_epres(df_raw: pd.DataFrame, df_ipc: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = df_raw.copy()

    col_ed = "Edicion" if "Edicion" in df.columns else "Edicion_Cat"
    ediciones_presentes = [e for e in ORDEN_EDICIONES if e in df[col_ed].astype(str).unique()]
    otras = [e for e in df[col_ed].dropna().astype(str).unique() if e not in ediciones_presentes]
    categorias_ed = ediciones_presentes + sorted(otras)
    df["Edicion_Cat"] = pd.Categorical(df[col_ed].astype(str), categories=categorias_ed, ordered=True)

    for col_p in ["PONDH", "PONDPGE"]:
        if col_p in df.columns:
            df[col_p] = pd.to_numeric(df[col_p], errors="coerce").fillna(1.0)
        else:
            df[col_p] = 1.0

    df["Ing_Fam_Nominal"] = (
        imputar_tramo_ingreso(df["s4p14_IngresoFamiliar"])
        if "s4p14_IngresoFamiliar" in df.columns
        else np.nan
    )
    df["Ing_Ind_Nominal"] = (
        imputar_tramo_ingreso(df["s4p15_IngresoIndividual"])
        if "s4p15_IngresoIndividual" in df.columns
        else np.nan
    )
    df, meta_ipc = deflactar_ingresos_constantes(df, df_ipc)

    if "Ind_Vulnerabilidad_Eco" in df.columns:
        df["Vuln_Eco_Pond"] = pd.to_numeric(df["Ind_Vulnerabilidad_Eco"], errors="coerce").fillna(0.0)
    else:
        insuf = pd.Series(0.0, index=df.index)
        if "s4p4_CapacidadAhorro" in df.columns:
            txt_ah = df["s4p4_CapacidadAhorro"].astype(str).str.lower()
            insuf = np.where(txt_ah.str.contains("no les alcanza|dificultad", na=False), 1.0, 0.0)

        hambre = (
            np.where(_es_afirmativo(df["s4p5_Hambre"]), 2.0, 0.0)
            if "s4p5_Hambre" in df.columns
            else 0.0
        )

        cols_asist = [c for c in df.columns if c.startswith("s4p2_")]
        asist = sum(_es_afirmativo(df[c]).astype(float) for c in cols_asist) if cols_asist else 0.0
        df["Vuln_Eco_Pond"] = (pd.Series(insuf, index=df.index) + hambre + asist).clip(0, ESCALA_VULNERABILIDAD)

    df["Estrato_Vulnerabilidad"] = pd.cut(
        df["Vuln_Eco_Pond"],
        bins=[-0.1, 0.5, 2.5, float(ESCALA_VULNERABILIDAD) + 1],
        labels=[
            "Sin vulnerabilidad (0)",
            "Vulnerabilidad moderada (1–2)",
            f"Vulnerabilidad alta (3–{ESCALA_VULNERABILIDAD})",
        ],
    )

    if "Ind_Solvencia_Hogar" in df.columns:
        df["Solvencia_Pond"] = pd.to_numeric(df["Ind_Solvencia_Hogar"], errors="coerce").fillna(0.0)
    else:
        cols_equip = [c for c in df.columns if c.startswith("s4p10_")]
        equip = sum(_es_afirmativo(df[c]).astype(float) for c in cols_equip) if cols_equip else 0.0
        auto = _es_afirmativo(df["s4p11_Auto"]).astype(float) if "s4p11_Auto" in df.columns else 0.0
        dom = (
            _es_afirmativo(df["s4p13_personalDomestico"]).astype(float)
            if "s4p13_personalDomestico" in df.columns
            else 0.0
        )
        cols_ajuste = [
            c
            for c in ["s4p3_Descapitalización", "s4p3_Refinanciamiento", "s4p3_Endeudamiento"]
            if c in df.columns
        ]
        sin_ajuste = sum(_es_negativo(df[c]).astype(float) for c in cols_ajuste) if cols_ajuste else 0.0
        df["Solvencia_Pond"] = (equip + auto + dom + sin_ajuste).clip(0, ESCALA_SOLVENCIA)

    df["Estrato_Solvencia"] = pd.cut(
        df["Solvencia_Pond"],
        bins=[-0.1, 6.5, 11.5, float(ESCALA_SOLVENCIA) + 1],
        labels=["Solvencia baja (0–6)", "Solvencia media (7–11)", f"Solvencia alta (12–{ESCALA_SOLVENCIA})"],
    )

    meta = {
        **meta_ipc,
        "registros": int(len(df)),
        "ediciones": categorias_ed,
        "escala_vuln": ESCALA_VULNERABILIDAD,
        "escala_solv": ESCALA_SOLVENCIA,
    }
    return df, meta
