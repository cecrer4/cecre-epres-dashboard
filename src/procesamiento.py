import re
import numpy as np
import pandas as pd
from src.config import (
    COLUMNAS_SELECCIONADAS,
    EDICION_A_PERIODO,
    FACTOR_TRAMO_ABIERTO_SUP,
    ORDEN_EDICIONES,
)


def formatear_periodo_es(yyyymm) -> str:
    if pd.isna(yyyymm):
        return ""
    meses = {
        1: "ene.", 2: "feb.", 3: "mar.", 4: "abr.", 5: "may.", 6: "jun.",
        7: "jul.", 8: "ago.", 9: "sep.", 10: "oct.", 11: "nov.", 12: "dic.",
    }
    anio, mes = divmod(int(yyyymm), 100)
    return f"{meses.get(mes, str(mes))} {anio}"


def calcular_punto_medio(rango_texto, factor_sup=FACTOR_TRAMO_ABIERTO_SUP):
    if pd.isna(rango_texto):
        return np.nan
    texto = str(rango_texto).strip().lower().replace(".", "").replace("$", "")
    if texto in ["nc", "ns/nc", "no contesta", ""]:
        return np.nan
    if texto in ["sin ingreso", "0"]:
        return 0.0

    nums = [float(x) for x in re.findall(r"\d+(?:,\d+)?", texto.replace(",", "."))]
    if "menos de" in texto and len(nums) >= 1:
        return nums[0] / 2.0
    if ("más de" in texto or "mas de" in texto) and len(nums) >= 1:
        return nums[0] * factor_sup
    if " a " in texto and len(nums) >= 2:
        return (nums[0] + nums[1]) / 2.0
    return np.nan


def _map_si_no(serie, valor_si=1, valor_no=0):
    s = serie.astype(str).str.strip().str.lower()
    return np.where(s.isin(["sí", "si"]), valor_si, np.where(s == "no", valor_no, np.nan))


def procesar_base_epres(df_raw: pd.DataFrame, df_ipc: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    df = df_raw[[c for c in COLUMNAS_SELECCIONADAS if c in df_raw.columns]].copy()
    df["ID"] = df["ID"].astype(str).str.strip()
    df["Edicion"] = df["Edicion"].astype(str).str.strip()

    df["IngresoFamiliar_Num"] = df["s4p14_IngresoFamiliar"].apply(calcular_punto_medio)
    df["IngresoIndividual_Num"] = df["s4p15_IngresoIndividual"].apply(calcular_punto_medio)

    df["Periodo"] = pd.to_numeric(df["Edicion"].map(EDICION_A_PERIODO), errors="coerce")
    ipc_ok = not df_ipc.empty

    if ipc_ok:
        df = df.merge(df_ipc, on="Periodo", how="left")
        periodo_base = int(df_ipc["Periodo"].max())
        periodo_base_txt = formatear_periodo_es(periodo_base)
        ipc_base = float(df_ipc.loc[df_ipc["Periodo"] == periodo_base, "IPC"].iloc[0])
        df["Factor_Inflacion"] = ipc_base / df["IPC"]
        df["IngresoFam_Real"] = df["IngresoFamiliar_Num"] * df["Factor_Inflacion"]
        df["IngresoInd_Real"] = df["IngresoIndividual_Num"] * df["Factor_Inflacion"]
    else:
        periodo_base = None
        periodo_base_txt = "Nominal"
        ipc_base = np.nan
        df["IPC"] = np.nan
        df["Factor_Inflacion"] = np.nan
        df["IngresoFam_Real"] = df["IngresoFamiliar_Num"]
        df["IngresoInd_Real"] = df["IngresoIndividual_Num"]

    ahorro = df["s4p4_CapacidadAhorro"].astype(str).str.strip().str.lower()
    df["IVE_Ahorro"] = np.where(
        ahorro.str.startswith("no les alcanza"), 1,
        np.where(ahorro.str.startswith("les alcanza"), 0, np.nan),
    )
    df["IVE_Hambre"] = _map_si_no(df["s4p5_Hambre"], valor_si=2, valor_no=0)

    cols_ayuda = [
        "s4p2_PlanNacional", "s4p2_PlanProvincial", "s4p2_PlanMunicipal",
        "s4p2_PlanOtro", "s4p2_AyudaAllegados",
    ]
    for col in cols_ayuda:
        df[f"tmp_{col}"] = _map_si_no(df[col], valor_si=1, valor_no=0)
    df["IVE_Ayuda"] = df[[f"tmp_{c}" for c in cols_ayuda]].sum(axis=1, min_count=len(cols_ayuda))
    df["Ind_Vulnerabilidad_Eco"] = df["IVE_Ahorro"] + df["IVE_Hambre"] + df["IVE_Ayuda"]
    df.drop(columns=[f"tmp_{c}" for c in cols_ayuda], inplace=True)

    df["Nivel_Vulnerabilidad"] = pd.cut(
        df["Ind_Vulnerabilidad_Eco"],
        bins=[-0.1, 0.5, 2.5, 8.5],
        labels=["Sin vulnerabilidad (0)", "Vulnerabilidad moderada (1–2)", "Vulnerabilidad alta (3–8)"],
    )

    cols_pos = [
        "s4p10_TV", "s4p10_Lavarropas", "s4p10_Lavavajillas", "s4p10_Microondas",
        "s4p10_Aire", "s4p10_Freezer", "s4p10_Alarma", "s4p10_Internet",
    ]
    tmp_solv = []
    for col in cols_pos:
        df[f"tmp_{col}"] = _map_si_no(df[col], valor_si=1, valor_no=0)
        tmp_solv.append(f"tmp_{col}")

    auto = df["s4p11_Auto"].astype(str).str.strip().str.lower()
    df["tmp_Auto"] = np.where(
        auto.isin(["1", "2", "3 o más", "3 o mas"]), 1,
        np.where(auto == "no", 0, np.nan),
    )
    tmp_solv.append("tmp_Auto")

    df["tmp_Domestico"] = _map_si_no(df["s4p13_personalDomestico"], valor_si=1, valor_no=0)
    tmp_solv.append("tmp_Domestico")

    for col in ["s4p3_Descapitalización", "s4p3_Refinanciamiento", "s4p3_Endeudamiento"]:
        df[f"tmp_{col}"] = _map_si_no(df[col], valor_si=0, valor_no=1)
        tmp_solv.append(f"tmp_{col}")

    df["Ind_Solvencia_Hogar"] = df[tmp_solv].sum(axis=1, min_count=len(tmp_solv))
    df.drop(columns=tmp_solv, inplace=True)

    df["Nivel_Solvencia"] = pd.cut(
        df["Ind_Solvencia_Hogar"],
        bins=[-0.1, 5.5, 8.5, 13.5],
        labels=["Solvencia baja (0–5)", "Solvencia media (6–8)", "Solvencia alta (9–13)"],
    )

    df["Tramo_Etario"] = pd.cut(
        pd.to_numeric(df["EdadEncNum"], errors="coerce"),
        bins=[14, 29, 44, 59, 120],
        labels=["15–29", "30–44", "45–59", "60+"],
        right=True,
    )
    df["Edicion_Cat"] = pd.Categorical(df["Edicion"], categories=ORDEN_EDICIONES, ordered=True)

    meta = {
        "ipc_ok": ipc_ok,
        "periodo_base": periodo_base,
        "periodo_base_txt": periodo_base_txt,
        "ipc_base": ipc_base,
        "n_total": len(df),
    }
    return df, meta
