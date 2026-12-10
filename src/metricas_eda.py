from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD


def _promedio_ponderado(grupo: pd.DataFrame, col_valor: str, col_peso: str = "PONDH") -> float:
    if col_valor not in grupo.columns:
        return np.nan
    peso_col = col_peso if col_peso in grupo.columns else "PONDH"
    w = pd.to_numeric(grupo[peso_col], errors="coerce").fillna(0.0) if peso_col in grupo.columns else pd.Series(1.0, index=grupo.index)
    v = pd.to_numeric(grupo[col_valor], errors="coerce")
    mask = v.notna() & (w > 0)
    if not mask.any() or w[mask].sum() == 0:
        return float(v.mean()) if v.notna().any() else np.nan
    return float(np.average(v[mask], weights=w[mask]))


def _mediana_ponderada(serie_val: pd.Series, serie_peso: pd.Series) -> float:
    v = pd.to_numeric(serie_val, errors="coerce")
    w = pd.to_numeric(serie_peso, errors="coerce").fillna(1.0)
    mask = v.notna() & (w > 0)
    if not mask.any():
        return np.nan
    v_ok = v[mask].to_numpy(dtype=float)
    w_ok = w[mask].to_numpy(dtype=float)
    orden = np.argsort(v_ok)
    v_ord = v_ok[orden]
    w_ord = w_ok[orden]
    acum = np.cumsum(w_ord) - 0.5 * w_ord
    corte = 0.5 * np.sum(w_ord)
    return float(np.interp(corte, acum, v_ord))


def _incidencia_si(df: pd.DataFrame, columnas_etiquetas: list[tuple[str, str]]) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["Concepto", "Pct"])
    pesos = pd.to_numeric(df["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in df.columns else pd.Series(1.0, index=df.index)
    tot = pesos.sum() if pesos.sum() > 0 else 1.0
    filas = []
    for col, etiqueta in columnas_etiquetas:
        if col not in df.columns:
            continue
        es_si = df[col].astype(str).str.strip().str.lower().isin({"si", "sí", "s", "1", "true"})
        pct = float(pesos[es_si].sum() / tot * 100.0)
        filas.append({"Concepto": etiqueta, "Pct": pct})
    return pd.DataFrame(filas).sort_values("Pct", ascending=True)


def fuentes_ingreso_ponderadas(df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        ("s4p1_Sueldos", "Sueldos / salarios"),
        ("s4p1_Jubilación", "Jubilación / pensión"),
        ("s4p1_Ganancias", "Ganancias / cuenta propia"),
        ("s4p1_AUPH", "AUH / asignaciones"),
        ("s4p1_Alquileres", "Alquileres"),
        ("s4p1_Intereses", "Intereses / rentas fin."),
        ("s4p1_SegDesempleo", "Seguro de desempleo"),
    ]
    return _incidencia_si(df, cols)


def estrategias_ajuste_ponderadas(df: pd.DataFrame) -> pd.DataFrame:
    cols = [
        ("s4p3_Refinanciamiento", "Refinanciamiento de deudas"),
        ("s4p3_Descapitalización", "Descapitalización (venta/ahorros)"),
        ("s4p3_Endeudamiento", "Endeudamiento"),
        ("s4p2_PlanNacional", "Plan social nacional"),
        ("s4p2_AyudaAllegados", "Ayuda de familiares/allegados"),
    ]
    return _incidencia_si(df, cols)


def construir_tabulado(df: pd.DataFrame, col_grupo: str = "Edicion_Cat", observed: bool = True) -> pd.DataFrame:
    if df is None or df.empty or col_grupo not in df.columns:
        return pd.DataFrame()

    filas = []
    for clave, g in df.groupby(col_grupo, observed=observed):
        if g.empty:
            continue
        pesos = pd.to_numeric(g["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in g.columns else pd.Series(1.0, index=g.index)
        pesos_ind = pd.to_numeric(g["PONDPGE"], errors="coerce").fillna(1.0) if "PONDPGE" in g.columns else pesos
        tot_p = pesos.sum() if pesos.sum() > 0 else 1.0
        vuln_s = pd.to_numeric(g["Vuln_Eco_Pond"], errors="coerce")
        pct_sin_vuln = float(pesos[vuln_s == 0].sum() / tot_p * 100.0)
        # Vulnerabilidad alta = 6 a 8 pts (mismo corte que las cajitas de la app y el informe PDF)
        pct_vuln_baja = float(pesos[(vuln_s >= 1) & (vuln_s < 3)].sum() / tot_p * 100.0)
        pct_vuln_media = float(pesos[(vuln_s >= 3) & (vuln_s < 6)].sum() / tot_p * 100.0)
        pct_vuln_alta = float(pesos[vuln_s >= 6].sum() / tot_p * 100.0)

        filas.append(
            {
                col_grupo: str(clave),
                "Casos_N": int(len(g)),
                "Hogares_Pond": float(tot_p),
                "Vuln_Eco_Pond": _promedio_ponderado(g, "Vuln_Eco_Pond", "PONDH"),
                "Sin_Vuln_Pct": pct_sin_vuln,
                "Vuln_Baja_Pct": pct_vuln_baja,
                "Vuln_Media_Pct": pct_vuln_media,
                "Vuln_Alta_Pct": pct_vuln_alta,
                "Solvencia_Pond": _promedio_ponderado(g, "Solvencia_Pond", "PONDH"),
                "Ing_Fam_Med_Pond": _mediana_ponderada(g["Ing_Fam_Real"], pesos),
                "Ing_Fam_Media_Pond": _promedio_ponderado(g, "Ing_Fam_Real", "PONDH"),
                "Ing_Ind_Med_Pond": _mediana_ponderada(g["Ing_Ind_Real"], pesos_ind),
                "Ing_Ind_Media_Pond": _promedio_ponderado(g, "Ing_Ind_Real", "PONDPGE" if "PONDPGE" in g.columns else "PONDH"),
            }
        )
    return pd.DataFrame(filas)


def distribucion_niveles_por_edicion(df: pd.DataFrame, col_nivel: str = "Estrato_Solvencia") -> pd.DataFrame:
    if df is None or df.empty or col_nivel not in df.columns:
        return pd.DataFrame()

    tmp = df.copy()
    tmp["_peso"] = pd.to_numeric(tmp["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in tmp.columns else 1.0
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


def serie_por_dimension_edicion(
    df: pd.DataFrame,
    col_dim: str,
    col_valor: str,
    estadistico: str = "mediana",
) -> pd.DataFrame:
    if df is None or df.empty or col_dim not in df.columns or col_valor not in df.columns:
        return pd.DataFrame()
    col_peso = "PONDPGE" if (col_valor == "Ing_Ind_Real" and "PONDPGE" in df.columns) else "PONDH"
    filas = []
    for ed, g_ed in df.groupby("Edicion_Cat", observed=True):
        fila = {"Edicion_Cat": str(ed)}
        for cat, g_cat in g_ed.groupby(col_dim, observed=True):
            if str(cat).strip() in {"", "nan", "None", "Nc"}:
                continue
            pesos = pd.to_numeric(g_cat[col_peso], errors="coerce").fillna(1.0) if col_peso in g_cat.columns else pd.Series(1.0, index=g_cat.index)
            if estadistico == "media":
                fila[str(cat)] = _promedio_ponderado(g_cat, col_valor, col_peso)
            else:
                fila[str(cat)] = _mediana_ponderada(g_cat[col_valor], pesos)
        filas.append(fila)
    return pd.DataFrame(filas)


def resumen_por_clase_social(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty or "s4p8_Clase" not in df.columns:
        return pd.DataFrame()
    orden_clases = ["Media Alta", "Media", "Media Baja", "Baja"]
    filas = []
    for cls, g in df.groupby("s4p8_Clase", observed=True):
        c_str = str(cls).strip()
        if c_str in {"", "nan", "None", "Nc", "Alta"} or len(g) < 10:
            continue
        pesos = pd.to_numeric(g["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in g.columns else pd.Series(1.0, index=g.index)
        filas.append(
            {
                "Clase": c_str,
                "Casos_N": int(len(g)),
                "Vuln_Eco_Pond": _promedio_ponderado(g, "Vuln_Eco_Pond", "PONDH"),
                "Solvencia_Pond": _promedio_ponderado(g, "Solvencia_Pond", "PONDH"),
                "Ing_Fam_Med_Pond": _mediana_ponderada(g["Ing_Fam_Real"], pesos),
                "Ing_Fam_Media_Pond": _promedio_ponderado(g, "Ing_Fam_Real", "PONDH"),
            }
        )
    res = pd.DataFrame(filas)
    if not res.empty:
        res["_ord"] = res["Clase"].map({k: i for i, k in enumerate(orden_clases)}).fillna(99)
        res = res.sort_values("_ord").drop(columns=["_ord"]).reset_index(drop=True)
    return res


def resumen_indicadores(df: pd.DataFrame) -> dict:
    if df is None or df.empty:
        return {
            "escala_solv": ESCALA_SOLVENCIA,
            "escala_vuln": ESCALA_VULNERABILIDAD,
            "n_total": 0,
            "ed_actual": "B-26",
            "ed_anterior": "A-24",
            "vuln_actual": 0.0,
            "vuln_anterior": 0.0,
            "vuln_max": 0.0,
            "ed_vuln_max": "C-25",
            "sin_vuln_actual": 0.0,
            "vuln_alta_actual": 0.0,
            "solv_actual": 0.0,
            "solv_anterior": 0.0,
            "pct_media_alta": 0.0,
            "pct_media": 0.0,
            "pct_alta": 0.0,
            "ing_fam_actual": 0.0,
            "ing_fam_anterior": 0.0,
            "ing_fam_min": 0.0,
            "ed_ing_min": "B-24",
            "ing_fam_media_actual": 0.0,
            "ing_fam_media_anterior": 0.0,
            "ing_fam_media_global": 0.0,
            "ing_ind_media_actual": 0.0,
            "vuln_media_global": 0.0,
            "solv_media_global": 0.0,
        }

    tab = construir_tabulado(df, "Edicion_Cat", observed=True)
    ed_actual = str(tab["Edicion_Cat"].iloc[-1]) if not tab.empty else "B-26"
    ed_anterior = str(tab["Edicion_Cat"].iloc[0]) if not tab.empty else "A-24"

    vuln_actual = float(tab["Vuln_Eco_Pond"].iloc[-1]) if not tab.empty else 0.0
    vuln_anterior = float(tab["Vuln_Eco_Pond"].iloc[0]) if not tab.empty else 0.0
    idx_vmax = int(tab["Vuln_Eco_Pond"].idxmax()) if not tab.empty else 0
    vuln_max = float(tab["Vuln_Eco_Pond"].iloc[idx_vmax]) if not tab.empty else 0.0
    ed_vuln_max = str(tab["Edicion_Cat"].iloc[idx_vmax]) if not tab.empty else "C-25"

    sin_vuln_actual = float(tab["Sin_Vuln_Pct"].iloc[-1]) if not tab.empty else 0.0
    vuln_alta_actual = float(tab["Vuln_Alta_Pct"].iloc[-1]) if not tab.empty else 0.0

    solv_actual = float(tab["Solvencia_Pond"].iloc[-1]) if not tab.empty else 0.0
    solv_anterior = float(tab["Solvencia_Pond"].iloc[0]) if not tab.empty else 0.0

    ing_fam_actual = float(tab["Ing_Fam_Med_Pond"].iloc[-1]) if not tab.empty else 0.0
    ing_fam_anterior = float(tab["Ing_Fam_Med_Pond"].iloc[0]) if not tab.empty else 0.0
    idx_imin = int(tab["Ing_Fam_Med_Pond"].idxmin()) if not tab.empty else 0
    ing_fam_min = float(tab["Ing_Fam_Med_Pond"].iloc[idx_imin]) if not tab.empty else 0.0
    ed_ing_min = str(tab["Edicion_Cat"].iloc[idx_imin]) if not tab.empty else "B-24"

    ing_fam_media_actual = float(tab["Ing_Fam_Media_Pond"].iloc[-1]) if not tab.empty else 0.0
    ing_fam_media_anterior = float(tab["Ing_Fam_Media_Pond"].iloc[0]) if not tab.empty else 0.0
    ing_ind_media_actual = float(tab["Ing_Ind_Media_Pond"].iloc[-1]) if not tab.empty else 0.0

    ing_fam_media_global = _promedio_ponderado(df, "Ing_Fam_Real", "PONDH")
    vuln_media_global = _promedio_ponderado(df, "Vuln_Eco_Pond", "PONDH")
    solv_media_global = _promedio_ponderado(df, "Solvencia_Pond", "PONDH")

    g_act = df[df["Edicion_Cat"].astype(str) == ed_actual]
    if g_act.empty:
        g_act = df
    pesos = pd.to_numeric(g_act["PONDH"], errors="coerce").fillna(1.0) if "PONDH" in g_act.columns else pd.Series(1.0, index=g_act.index)
    tot = pesos.sum() if pesos.sum() > 0 else 1.0
    estratos = g_act["Estrato_Solvencia"].astype(str) if "Estrato_Solvencia" in g_act.columns else pd.Series("", index=g_act.index)

    pct_media = float(pesos[estratos.str.contains("media", case=False, na=False)].sum() / tot * 100.0)
    pct_alta = float(pesos[estratos.str.contains("alta", case=False, na=False)].sum() / tot * 100.0)
    pct_media_alta = pct_media + pct_alta

    return {
        "escala_solv": ESCALA_SOLVENCIA,
        "escala_vuln": ESCALA_VULNERABILIDAD,
        "n_total": int(len(df)),
        "ed_actual": ed_actual,
        "ed_anterior": ed_anterior,
        "vuln_actual": vuln_actual,
        "vuln_anterior": vuln_anterior,
        "vuln_max": vuln_max,
        "ed_vuln_max": ed_vuln_max,
        "sin_vuln_actual": sin_vuln_actual,
        "vuln_alta_actual": vuln_alta_actual,
        "solv_actual": solv_actual,
        "solv_anterior": solv_anterior,
        "pct_media_alta": pct_media_alta,
        "pct_media": pct_media,
        "pct_alta": pct_alta,
        "ing_fam_actual": ing_fam_actual,
        "ing_fam_anterior": ing_fam_anterior,
        "ing_fam_min": ing_fam_min,
        "ed_ing_min": ed_ing_min,
        "ing_fam_media_actual": ing_fam_media_actual,
        "ing_fam_media_anterior": ing_fam_media_anterior,
        "ing_fam_media_global": float(ing_fam_media_global) if pd.notna(ing_fam_media_global) else 0.0,
        "ing_ind_media_actual": ing_ind_media_actual,
        "vuln_media_global": float(vuln_media_global) if pd.notna(vuln_media_global) else 0.0,
        "solv_media_global": float(solv_media_global) if pd.notna(solv_media_global) else 0.0,
    }
