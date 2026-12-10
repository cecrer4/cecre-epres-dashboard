"""
Cálculo de todos los insumos cuantitativos del informe automático EPRES.

Todo lo que el texto menciona sale de acá: no hay valores fijos en la redacción.
Cada estimación de edición incluye su error estándar aproximado, para que la
narrativa pueda distinguir cambios estadísticamente significativos de simple
ruido muestral (n ≈ 300 casos por edición).
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD
from src.metricas_eda import (
    _mediana_ponderada,
    estrategias_ajuste_ponderadas,
    fuentes_ingreso_ponderadas,
    resumen_por_clase_social,
    serie_por_dimension_edicion,
)

# Mes de relevamiento de cada edición (mismo diccionario que usa la deflación).
try:
    from src.procesamiento import MES_CAMPO_EDICION, MESES_ES
except Exception:  # pragma: no cover
    MES_CAMPO_EDICION, MESES_ES = {}, {}

SEMILLA_BOOTSTRAP = 20261210
N_BOOTSTRAP = 300

TRAMOS_EDAD_AMPLIOS = [
    (15, 29, "15 a 29 años"),
    (30, 44, "30 a 44 años"),
    (45, 59, "45 a 59 años"),
    (60, 74, "60 a 74 años"),
    (75, 120, "75 años y más"),
]

ESTRATOS_VULN = {
    "sin": ("Sin vulnerabilidad (0 pts)", lambda v: v == 0),
    "baja": ("Vulnerabilidad baja (1–2 pts)", lambda v: (v >= 1) & (v <= 2)),
    "intermedia": ("Vulnerabilidad intermedia (3–5 pts)", lambda v: (v >= 3) & (v <= 5)),
    "alta": (f"Vulnerabilidad alta (6–{ESCALA_VULNERABILIDAD} pts)", lambda v: v >= 6),
}
ESTRATOS_SOLV = {
    "baja": ("Solvencia baja (0–5 pts)", lambda v: v <= 5),
    "media": ("Solvencia media (6–10 pts)", lambda v: (v >= 6) & (v <= 10)),
    "alta": (f"Solvencia alta (11–{ESCALA_SOLVENCIA} pts)", lambda v: v >= 11),
}


# --------------------------------------------------------------------------- #
# Estimadores ponderados con error estándar
# --------------------------------------------------------------------------- #
def _pesos(g: pd.DataFrame, col: str = "PONDH") -> pd.Series:
    if col in g.columns:
        return pd.to_numeric(g[col], errors="coerce").fillna(0.0)
    return pd.Series(1.0, index=g.index)


def _n_efectivo(w: np.ndarray) -> float:
    """Tamaño muestral efectivo de Kish: (Σw)² / Σw²."""
    s2 = float(np.sum(w ** 2))
    return float(np.sum(w) ** 2 / s2) if s2 > 0 else 0.0


def media_ponderada_se(valores: pd.Series, pesos: pd.Series) -> tuple[float, float]:
    v = pd.to_numeric(valores, errors="coerce")
    w = pd.to_numeric(pesos, errors="coerce").fillna(0.0)
    m = v.notna() & (w > 0)
    if m.sum() < 2:
        return np.nan, np.nan
    v, w = v[m].to_numpy(float), w[m].to_numpy(float)
    mu = float(np.average(v, weights=w))
    var = float(np.average((v - mu) ** 2, weights=w))
    neff = _n_efectivo(w)
    return mu, float(np.sqrt(var / neff)) if neff > 1 else np.nan


def proporcion_ponderada_se(condicion: pd.Series, pesos: pd.Series) -> tuple[float, float]:
    """Devuelve (porcentaje, error estándar en puntos porcentuales)."""
    w = pd.to_numeric(pesos, errors="coerce").fillna(0.0).to_numpy(float)
    c = condicion.fillna(False).to_numpy(bool)
    if w.sum() <= 0:
        return np.nan, np.nan
    p = float(w[c].sum() / w.sum())
    neff = _n_efectivo(w)
    se = float(np.sqrt(p * (1 - p) / neff)) if neff > 1 else np.nan
    return p * 100.0, se * 100.0


def mediana_ponderada_se(valores: pd.Series, pesos: pd.Series, semilla: int = SEMILLA_BOOTSTRAP) -> tuple[float, float]:
    """Mediana ponderada con error estándar por bootstrap (semilla fija: resultado reproducible)."""
    v = pd.to_numeric(valores, errors="coerce")
    w = pd.to_numeric(pesos, errors="coerce").fillna(0.0)
    m = v.notna() & (w > 0)
    if m.sum() < 5:
        return np.nan, np.nan
    v, w = v[m].reset_index(drop=True), w[m].reset_index(drop=True)
    est = _mediana_ponderada(v, w)
    rng = np.random.default_rng(semilla)
    n = len(v)
    reps = np.empty(N_BOOTSTRAP)
    for b in range(N_BOOTSTRAP):
        idx = rng.integers(0, n, n)
        reps[b] = _mediana_ponderada(v.iloc[idx], w.iloc[idx])
    return float(est), float(np.nanstd(reps, ddof=1))


# --------------------------------------------------------------------------- #
# Tabulados
# --------------------------------------------------------------------------- #
def periodo_campo_texto(edicion: str) -> str:
    cod = MES_CAMPO_EDICION.get(str(edicion))
    if not cod:
        return ""
    return f"{MESES_ES.get(int(cod[4:]), cod[4:]).lower()} de {cod[:4]}"


def tabulado_con_errores(df: pd.DataFrame, col_grupo: str = "Edicion_Cat") -> pd.DataFrame:
    """Indicadores centrales por grupo, cada uno con su error estándar (sufijo _SE)."""
    filas = []
    for clave, g in df.groupby(col_grupo, observed=True):
        if g.empty:
            continue
        wh, wp = _pesos(g, "PONDH"), _pesos(g, "PONDPGE" if "PONDPGE" in g.columns else "PONDH")
        vuln = pd.to_numeric(g["Vuln_Eco_Pond"], errors="coerce")
        solv = pd.to_numeric(g["Solvencia_Pond"], errors="coerce")
        fila: dict = {col_grupo: str(clave), "Casos_N": int(len(g)), "Hogares_Pond": float(wh.sum())}
        fila["Vuln"], fila["Vuln_SE"] = media_ponderada_se(vuln, wh)
        fila["Solv"], fila["Solv_SE"] = media_ponderada_se(solv, wh)
        fila["IngFam_Med"], fila["IngFam_Med_SE"] = mediana_ponderada_se(g["Ing_Fam_Real"], wh)
        fila["IngFam_Media"], fila["IngFam_Media_SE"] = media_ponderada_se(g["Ing_Fam_Real"], wh)
        fila["IngInd_Med"], fila["IngInd_Med_SE"] = mediana_ponderada_se(g["Ing_Ind_Real"], wp)
        fila["IngInd_Media"], fila["IngInd_Media_SE"] = media_ponderada_se(g["Ing_Ind_Real"], wp)
        if "Ing_Fam_Per_Capita_Real" in g.columns:
            fila["IngPC_Media"], fila["IngPC_Media_SE"] = media_ponderada_se(g["Ing_Fam_Per_Capita_Real"], wh)
        for k, (_, cond) in ESTRATOS_VULN.items():
            fila[f"PctVuln_{k}"], fila[f"PctVuln_{k}_SE"] = proporcion_ponderada_se(cond(vuln), wh)
        for k, (_, cond) in ESTRATOS_SOLV.items():
            fila[f"PctSolv_{k}"], fila[f"PctSolv_{k}_SE"] = proporcion_ponderada_se(cond(solv), wh)
        filas.append(fila)
    return pd.DataFrame(filas)


def _incidencias_por_edicion(df: pd.DataFrame, funcion, ediciones: list[str]) -> pd.DataFrame:
    """Matriz concepto × edición (en %) para fuentes de ingreso o estrategias de ajuste."""
    cols = {}
    for ed in ediciones:
        sub = df[df["Edicion_Cat"].astype(str) == ed]
        if sub.empty:
            continue
        r = funcion(sub)
        cols[ed] = r.set_index("Concepto")["Pct"]
    out = pd.DataFrame(cols)
    if out.empty:
        return out
    out["Consolidado"] = funcion(df).set_index("Concepto")["Pct"]
    return out.sort_values(ediciones[-1], ascending=False)


def _tramo_amplio(edad: pd.Series) -> pd.Series:
    e = pd.to_numeric(edad, errors="coerce")
    out = pd.Series(pd.NA, index=edad.index, dtype="object")
    for lo, hi, lab in TRAMOS_EDAD_AMPLIOS:
        out[(e >= lo) & (e <= hi)] = lab
    return pd.Categorical(out, categories=[t[2] for t in TRAMOS_EDAD_AMPLIOS], ordered=True)


def _por_dimension(df: pd.DataFrame, col: str) -> pd.DataFrame:
    res = tabulado_con_errores(df, col)
    return res[~res[col].isin(["", "nan", "None", "Nc", "<NA>"])].reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Paquete completo
# --------------------------------------------------------------------------- #
def _base_legible(meta: dict) -> str:
    """'Octubre 2026 (202610)' -> 'octubre de 2026'."""
    cod = str(meta.get("periodo_base", ""))
    if len(cod) == 6 and cod.isdigit() and MESES_ES:
        return f"{MESES_ES[int(cod[4:])].lower()} de {cod[:4]}"
    return str(meta.get("base_monetaria", "")).split(" (")[0]


def _clave_tramo(t: str) -> float:
    m = re.match(r"\s*(\d+)", str(t))
    return float(m.group(1)) if m else float("inf")


def _texto_tramos(sel: list[str], disponibles: list[str]) -> str:
    """'15 a 19', '20 a 24', '25 a 29' -> 'de 15 a 29 años (3 tramos)' si son contiguos."""
    orden = sorted(disponibles, key=_clave_tramo)
    idx = sorted(orden.index(t) for t in sel if t in orden)
    if idx and idx == list(range(idx[0], idx[-1] + 1)) and len(idx) > 1:
        desde = re.match(r"\s*(\d+)", orden[idx[0]])
        hasta = re.findall(r"(\d+)", orden[idx[-1]])
        if desde and hasta:
            return f"de {desde.group(1)} a {hasta[-1]} años ({len(idx)} tramos)"
    return ", ".join(sorted(sel, key=_clave_tramo)) + (" años" if sel else "")


def describir_filtros(selecciones: dict, n_filtrado: int, n_total: int) -> dict:
    """
    selecciones = {"Ediciones": (elegidas, disponibles), "Tramo etario": (...), "Género": (...)}
    Una selección vacía o completa equivale a "sin filtro" en esa dimensión (igual que en la app).
    """
    detalle, hay_filtro = [], False
    for dim, (sel, disp) in selecciones.items():
        sel, disp = [str(x) for x in (sel or [])], [str(x) for x in (disp or [])]
        filtra = bool(sel) and set(sel) != set(disp)
        hay_filtro |= filtra
        if not filtra:
            texto = "todas" if dim != "Tramo etario" else "todos los tramos"
            if dim == "Género":
                texto = "todos"
        elif dim == "Tramo etario":
            texto = _texto_tramos(sel, disp)
        elif dim == "Ediciones":
            texto = ", ".join(x for x in disp if x in sel)
        else:
            texto = ", ".join(sel)
        detalle.append({"dimension": dim, "texto": texto, "filtra": filtra})
    num = lambda x: f"{x:,}".replace(",", ".")
    return {
        "hay_filtro": hay_filtro,
        "detalle": detalle,
        "n": int(n_filtrado),
        "n_total": int(n_total),
        "n_txt": num(int(n_filtrado)),
        "n_total_txt": num(int(n_total)),
        "pct": 100.0 * n_filtrado / n_total if n_total else float("nan"),
        "resumen": "; ".join(f"{f['dimension'].lower()}: {f['texto']}" for f in detalle if f["filtra"]),
    }


def construir_datos_informe(df: pd.DataFrame, meta: dict | None = None, filtros: dict | None = None) -> dict:
    """Arma el paquete de datos que consumen la narrativa, los gráficos y la plantilla."""
    meta = meta or {}
    df = df.copy()
    ediciones = [str(e) for e in df["Edicion_Cat"].cat.categories if (df["Edicion_Cat"].astype(str) == str(e)).any()]
    if not ediciones:
        raise ValueError("La base no tiene ediciones con datos.")
    ed_act = ediciones[-1]
    ed_prev = ediciones[-2] if len(ediciones) > 1 else None
    ed_ini = ediciones[0]

    tab = tabulado_con_errores(df, "Edicion_Cat")
    tab["Edicion_Cat"] = pd.Categorical(tab["Edicion_Cat"], categories=ediciones, ordered=True)
    tab = tab.sort_values("Edicion_Cat").reset_index(drop=True)
    tab["Edicion_Cat"] = tab["Edicion_Cat"].astype(str)

    df["Tramo_Amplio"] = _tramo_amplio(df["EdadEncNum"]) if "EdadEncNum" in df.columns else pd.NA

    sub_act = df[df["Edicion_Cat"].astype(str) == ed_act]
    sub_prev = df[df["Edicion_Cat"].astype(str) == ed_prev] if ed_prev else df.iloc[0:0]

    datos = {
        "filtros": filtros if filtros and filtros.get("hay_filtro") else None,
        "ediciones": ediciones,
        "ed_act": ed_act,
        "ed_prev": ed_prev,
        "ed_ini": ed_ini,
        "campo": {e: periodo_campo_texto(e) for e in ediciones},
        "n_total": int(len(df)),
        "meta": meta,
        "base_monetaria": meta.get("base_monetaria", "pesos constantes"),
        "base_txt": _base_legible(meta),
        "fuente_ipc": str(meta.get("fuente_ipc", "IPC Región Pampeana - INDEC")).split(" (")[0].replace(" - ", " del "),
        "tab": tab,
        # Fuentes de ingreso y estrategias de ajuste por edición
        "fuentes": _incidencias_por_edicion(df, fuentes_ingreso_ponderadas, ediciones),
        "ajuste": _incidencias_por_edicion(df, estrategias_ajuste_ponderadas, ediciones),
        # Brechas: edición actual y acumulado de la serie
        "genero_act": _por_dimension(sub_act, "s1p2_GeneroEnc"),
        "genero_prev": _por_dimension(sub_prev, "s1p2_GeneroEnc") if not sub_prev.empty else pd.DataFrame(),
        "genero_total": _por_dimension(df, "s1p2_GeneroEnc"),
        "edad_act": _por_dimension(sub_act, "Tramo_Amplio"),
        "edad_total": _por_dimension(df, "Tramo_Amplio"),
        "clase_act": resumen_por_clase_social(sub_act),
        "clase_total": resumen_por_clase_social(df),
        # Series para gráficos (mismas funciones que usa el monitor)
        "serie_ing_genero": serie_por_dimension_edicion(df, "s1p2_GeneroEnc", "Ing_Ind_Real", estadistico="mediana"),
        "serie_ing_edad": serie_por_dimension_edicion(
            df.assign(EdadEncIntervalo=df["Tramo_Amplio"]), "EdadEncIntervalo", "Ing_Fam_Real", estadistico="mediana"
        ),
    }
    return datos
