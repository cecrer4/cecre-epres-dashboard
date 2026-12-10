from __future__ import annotations

import re
import unicodedata
import numpy as np
import pandas as pd

from src.api_indec import obtener_serie_ipc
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

MESES_ES = {
    1: "Enero",
    2: "Febrero",
    3: "Marzo",
    4: "Abril",
    5: "Mayo",
    6: "Junio",
    7: "Julio",
    8: "Agosto",
    9: "Septiembre",
    10: "Octubre",
    11: "Noviembre",
    12: "Diciembre",
}

PERIODO_BASE_CONSTANTE = "202610"
REGION_IPC_DEFAULT = "Pampeana"

SUFIJOS_EQUIP_EXCLUIDOS = {
    "_motoelectrica",
    "_autoelectrico",
    "_monoelectrica",
}


def _normalizar_nombre_col(nombre: str) -> str:
    txt = unicodedata.normalize("NFKD", str(nombre).strip().lower())
    return "".join(ch for ch in txt if not unicodedata.combining(ch))


def _es_columna_equip_valida(col: str) -> bool:
    norm = _normalizar_nombre_col(col)
    if not norm.startswith("s4p10_"):
        return False
    return not any(norm.endswith(suf) for suf in SUFIJOS_EQUIP_EXCLUIDOS)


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


def _puntos_autos(serie: pd.Series, max_autos: int = 3) -> pd.Series:
    """Devuelve 0, 1, 2 o 3 puntos según la cantidad de autos declarada en s4p11_Auto."""
    num = pd.to_numeric(serie, errors="coerce")

    def _extraer_si_na(val):
        if val is None or pd.isna(val):
            return 0.0
        txt = str(val).strip().lower()
        if not txt or txt in {"no", "n", "ninguno", "sin auto", "0", "nc", "ns/nc", "nan", "none"}:
            return 0.0
        if txt in {"si", "sí", "s", "true", "yes"}:
            return 1.0
        m = re.search(r"\d+", txt)
        if m:
            return float(m.group(0))
        return 0.0

    valores = num.where(num.notna(), serie.map(_extraer_si_na)).fillna(0.0)
    return pd.to_numeric(valores, errors="coerce").fillna(0.0).clip(0.0, float(max_autos))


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


def _preparar_serie_ipc(
    df_ipc: pd.DataFrame | None,
    region: str = REGION_IPC_DEFAULT,
) -> pd.Series:
    if df_ipc is None or df_ipc.empty:
        df_ipc = obtener_serie_ipc(region=region)

    df_clean = df_ipc.copy()

    if "tipo_de_indicador" in df_clean.columns:
        df_clean = df_clean[
            df_clean["tipo_de_indicador"].astype(str).str.strip() == "Indice"
        ]
    if "nivel" in df_clean.columns:
        df_clean = df_clean[
            df_clean["nivel"].astype(str).str.strip() == "Nivel General"
        ]
    if "codigo" in df_clean.columns:
        df_clean = df_clean[
            df_clean["codigo"].astype(str).str.strip().isin({"0", "00"})
        ]
    if "region" in df_clean.columns:
        df_clean = df_clean[df_clean["region"].astype(str).str.strip() == region]

    col_valor = "ipc" if "ipc" in df_clean.columns else "valor"
    if "periodo" not in df_clean.columns or col_valor not in df_clean.columns:
        raise RuntimeError(
            f"El DataFrame de IPC debe contener 'periodo' y 'ipc' o 'valor'. Columnas: {list(df_clean.columns)}"
        )

    df_clean["periodo"] = df_clean["periodo"].astype(str).str.strip()
    df_clean["_idx_val"] = pd.to_numeric(df_clean[col_valor], errors="coerce")
    df_clean = df_clean.dropna(subset=["periodo", "_idx_val"])
    df_clean = df_clean[df_clean["_idx_val"] >= 100.0]

    if df_clean.empty:
        raise RuntimeError(
            f"La serie del IPC está vacía tras filtrar Nivel General / Indice para '{region}'."
        )

    return (
        df_clean.drop_duplicates("periodo", keep="last")
        .sort_values("periodo")
        .set_index("periodo")["_idx_val"]
        .astype(float)
    )


def _formatear_periodo_es(periodo_yyyymm: str) -> str:
    p = str(periodo_yyyymm).strip()
    if len(p) == 6 and p.isdigit():
        anio = int(p[:4])
        mes = int(p[4:6])
        nombre_mes = MESES_ES.get(mes, f"Mes {mes}")
        return f"{nombre_mes} {anio} ({p})"
    return p


def deflactar_ingresos_constantes(
    df: pd.DataFrame,
    df_ipc: pd.DataFrame | None = None,
    region_ipc: str = REGION_IPC_DEFAULT,
) -> tuple[pd.DataFrame, dict]:
    serie_ipc = _preparar_serie_ipc(df_ipc, region=region_ipc)

    if PERIODO_BASE_CONSTANTE in serie_ipc.index:
        periodo_base_cod = PERIODO_BASE_CONSTANTE
    else:
        periodo_base_cod = str(serie_ipc.index.max())

    periodo_base_txt = _formatear_periodo_es(periodo_base_cod)
    ipc_base = float(serie_ipc.loc[periodo_base_cod])
    if ipc_base <= 0:
        raise RuntimeError(
            f"El índice IPC base ({ipc_base}) en '{periodo_base_cod}' no es válido."
        )

    out = df.copy()
    ediciones_en_base = sorted(
        out["Edicion_Cat"].dropna().astype(str).unique().tolist()
    )
    ediciones_sin_mes = [e for e in ediciones_en_base if e not in MES_CAMPO_EDICION]
    if ediciones_sin_mes:
        raise RuntimeError(
            f"Ediciones sin mes de campo asignado en MES_CAMPO_EDICION: {ediciones_sin_mes}."
        )

    out["_periodo_campo"] = out["Edicion_Cat"].astype(str).map(MES_CAMPO_EDICION)
    out["_ipc_edicion"] = out["_periodo_campo"].map(serie_ipc)

    faltantes = sorted(
        out.loc[out["_ipc_edicion"].isna(), "Edicion_Cat"].astype(str).unique().tolist()
    )
    if faltantes:
        raise RuntimeError(
            f"Faltan valores de IPC en la serie para las ediciones: {faltantes}"
        )

    out["_factor_deflactor"] = ipc_base / out["_ipc_edicion"].astype(float)
    out["Ing_Fam_Real"] = out["Ing_Fam_Nominal"] * out["_factor_deflactor"]
    out["Ing_Ind_Real"] = out["Ing_Ind_Nominal"] * out["_factor_deflactor"]

    meta_ipc = {
        "precios_constantes": True,
        "base_monetaria": periodo_base_txt,
        "periodo_base": periodo_base_cod,
        "ipc_base": round(ipc_base, 4),
        "fuente_ipc": f"IPC Región {region_ipc} - INDEC (Nivel General, Índice)",
    }
    return (
        out.drop(columns=["_periodo_campo", "_ipc_edicion", "_factor_deflactor"]),
        meta_ipc,
    )


def _calcular_ingreso_per_capita_real(df: pd.DataFrame) -> pd.Series:
    """Calcula el ingreso per cápita real del hogar si existe variable de integrantes/miembros."""
    candidatas = [
        "s1p1_Habitantes",  # EPRES: cantidad de personas que viven en el hogar
        "CantMiembrosHogar",
        "Cant_Miembros_Hogar",
        "MiembrosHogar",
        "Miembros_Hogar",
        "TotalMiembros",
        "Total_Miembros",
        "IntegrantesHogar",
        "Integrantes_Hogar",
        "TamanoHogar",
        "Tamano_Hogar",
        "CantPersonasHogar",
        "PersonasHogar",
    ]
    for col in candidatas:
        if col in df.columns:
            # Acepta números o textos como "11 o más" (se toma el número inicial como cota inferior).
            miembros = pd.to_numeric(
                df[col].astype(str).str.extract(r"(\d+)", expand=False), errors="coerce"
            )
            valido = miembros.where(miembros > 0, np.nan)
            return df["Ing_Fam_Real"] / valido
    return pd.Series(np.nan, index=df.index, dtype=float)


def procesar_base_epres(
    df_raw: pd.DataFrame,
    df_ipc: pd.DataFrame | None = None,
    region_ipc: str = REGION_IPC_DEFAULT,
) -> tuple[pd.DataFrame, dict]:
    df = df_raw.copy()

    col_ed = "Edicion" if "Edicion" in df.columns else "Edicion_Cat"
    ediciones_presentes = [
        e for e in ORDEN_EDICIONES if e in df[col_ed].astype(str).unique()
    ]
    otras = [
        e
        for e in df[col_ed].dropna().astype(str).unique()
        if e not in ediciones_presentes
    ]
    categorias_ed = ediciones_presentes + sorted(otras)
    df["Edicion_Cat"] = pd.Categorical(
        df[col_ed].astype(str), categories=categorias_ed, ordered=True
    )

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
    df, meta_ipc = deflactar_ingresos_constantes(df, df_ipc, region_ipc=region_ipc)
    df["Ing_Fam_Per_Capita_Real"] = _calcular_ingreso_per_capita_real(df)

    if "Ind_Vulnerabilidad_Eco" in df.columns:
        df["Vuln_Eco_Pond"] = (
            pd.to_numeric(df["Ind_Vulnerabilidad_Eco"], errors="coerce").fillna(0.0)
        )
    else:
        insuf = pd.Series(0.0, index=df.index)
        if "s4p4_CapacidadAhorro" in df.columns:
            txt_ah = df["s4p4_CapacidadAhorro"].astype(str).str.lower()
            insuf = np.where(
                txt_ah.str.contains("no les alcanza|dificultad", na=False), 1.0, 0.0
            )

        hambre = (
            np.where(_es_afirmativo(df["s4p5_Hambre"]), 2.0, 0.0)
            if "s4p5_Hambre" in df.columns
            else 0.0
        )

        cols_asist = [c for c in df.columns if c.startswith("s4p2_")]
        asist = (
            sum(_es_afirmativo(df[c]).astype(float) for c in cols_asist)
            if cols_asist
            else 0.0
        )
        df["Vuln_Eco_Pond"] = (
            pd.Series(insuf, index=df.index) + hambre + asist
        ).clip(0, ESCALA_VULNERABILIDAD)

    limite_sup_vuln = max(
        float(ESCALA_VULNERABILIDAD) + 1.0, float(df["Vuln_Eco_Pond"].max()) + 1.0
    )
    df["Estrato_Vulnerabilidad"] = pd.cut(
        df["Vuln_Eco_Pond"],
        bins=[-0.1, 0.5, 2.5, 5.5, limite_sup_vuln],
        labels=[
            "Sin vulnerabilidad (0)",
            "Vulnerabilidad baja (1–2)",
            "Vulnerabilidad intermedia (3–5)",
            f"Vulnerabilidad alta (6–{ESCALA_VULNERABILIDAD})",
        ],
    )

    if "Ind_Solvencia_Hogar" in df.columns:
        df["Solvencia_Pond"] = (
            pd.to_numeric(df["Ind_Solvencia_Hogar"], errors="coerce").fillna(0.0)
        )
    else:
        cols_equip = [c for c in df.columns if _es_columna_equip_valida(c)]
        equip = (
            sum(_es_afirmativo(df[c]).astype(float) for c in cols_equip)
            if cols_equip
            else 0.0
        )
        equip = np.minimum(equip, 8.0)

        auto = (
            _puntos_autos(df["s4p11_Auto"], max_autos=3)
            if "s4p11_Auto" in df.columns
            else 0.0
        )
        dom = (
            _es_afirmativo(df["s4p13_personalDomestico"]).astype(float)
            if "s4p13_personalDomestico" in df.columns
            else 0.0
        )
        cols_ajuste = [
            c
            for c in [
                "s4p3_Descapitalización",
                "s4p3_Refinanciamiento",
                "s4p3_Endeudamiento",
            ]
            if c in df.columns
        ]
        sin_ajuste = (
            sum(_es_negativo(df[c]).astype(float) for c in cols_ajuste)
            if cols_ajuste
            else 0.0
        )
        df["Solvencia_Pond"] = (
            pd.Series(equip, index=df.index) + auto + dom + sin_ajuste
        ).clip(0, ESCALA_SOLVENCIA)

    limite_sup = max(
        float(ESCALA_SOLVENCIA) + 1.0, float(df["Solvencia_Pond"].max()) + 1.0
    )
    df["Estrato_Solvencia"] = pd.cut(
        df["Solvencia_Pond"],
        bins=[-0.1, 5.5, 10.5, limite_sup],
        labels=[
            "Solvencia baja (0–5)",
            "Solvencia media (6–10)",
            f"Solvencia alta (11–{ESCALA_SOLVENCIA})",
        ],
    )

    meta = {
        **meta_ipc,
        "registros": int(len(df)),
        "ediciones": categorias_ed,
        "escala_vuln": ESCALA_VULNERABILIDAD,
        "escala_solv": ESCALA_SOLVENCIA,
    }
    return df, meta
