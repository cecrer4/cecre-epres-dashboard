"""
Motor de redacción por reglas del informe EPRES.

Cada oración se construye a partir de los datos calculados en `datos.py`.
Las reglas son explícitas y auditables:

* Intensidad de una variación relativa (|Δ%|): < 2 estable · < 5 leve ·
  < 10 moderada · < 20 marcada · ≥ 20 muy pronunciada.
* Intensidad de una variación en puntos porcentuales (|Δ pp|): < 1 estable ·
  < 3 leve · < 7 moderada · ≥ 7 marcada.
* Significatividad: z = Δ / √(EE₁² + EE₂²). |z| ≥ 1,96 se informa como
  estadísticamente significativa al 95%; 1,645 ≤ |z| < 1,96 como significativa
  al 90%; por debajo, como dentro del margen de error muestral.
* Trayectoria: máximos y mínimos de la serie, racha de subas o bajas que
  termina en la última edición y posición frente al promedio de la serie.

Para cambiar el tono o los umbrales, se editan las constantes de abajo.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD

UMBRALES_REL = [(2, "estable"), (5, "leve"), (10, "moderada"), (20, "marcada"), (math.inf, "muy pronunciada")]
UMBRALES_PP = [(1, "estable"), (3, "leve"), (7, "moderada"), (math.inf, "marcada")]
Z_95, Z_90 = 1.96, 1.645


# --------------------------------------------------------------------------- #
# Formato numérico (convención argentina: punto de miles, coma decimal)
# --------------------------------------------------------------------------- #
def num(x, dec: int = 0) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "s/d"
    s = f"{float(x):,.{dec}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def pesos(x) -> str:
    return "s/d" if x is None or not np.isfinite(x) else f"${num(x, 0)}"


def pct(x, dec: int = 1) -> str:
    return "s/d" if x is None or not np.isfinite(x) else f"{num(x, dec)}%"


def pp(x, dec: int = 1) -> str:
    return f"{num(abs(x), dec)} p.p."


def var_rel(a: float, b: float) -> float:
    return (a / b - 1.0) * 100.0 if b and np.isfinite(a) and np.isfinite(b) and b != 0 else np.nan


def _intensidad(valor_abs: float, umbrales) -> str:
    for lim, palabra in umbrales:
        if valor_abs < lim:
            return palabra
    return umbrales[-1][1]


def _lista(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " y " + items[-1]


# --------------------------------------------------------------------------- #
# Significatividad
# --------------------------------------------------------------------------- #
def z_dif(a, se_a, b, se_b) -> float:
    den = math.sqrt((se_a or 0) ** 2 + (se_b or 0) ** 2)
    return (a - b) / den if den > 0 and np.isfinite(a) and np.isfinite(b) else np.nan


def calificar_significancia(z: float) -> str:
    if not np.isfinite(z):
        return ""
    if abs(z) >= Z_95:
        return "estadísticamente significativa al 95%"
    if abs(z) >= Z_90:
        return "significativa solo al 90% de confianza"
    return "dentro del margen de error muestral"


def es_significativo(z: float) -> bool:
    return bool(np.isfinite(z) and abs(z) >= Z_95)


# --------------------------------------------------------------------------- #
# Frases de cambio
# --------------------------------------------------------------------------- #
def frase_variacion_relativa(nombre: str, act, prev, ed_prev: str, fmt=pesos, z: float = np.nan, femenino: bool = True) -> str:
    """Ej.: 'la mediana ... registró una caída marcada de 13,4% frente a A-26 ($2.088.012 → $1.808.522), diferencia estadísticamente significativa al 95%'."""
    v = var_rel(act, prev)
    if not np.isfinite(v):
        return ""
    inten = _intensidad(abs(v), UMBRALES_REL)
    sig = calificar_significancia(z)
    sig_txt = f", diferencia {sig}" if sig else ""
    if inten == "estable":
        verbo = "se mantuvo prácticamente estable" if femenino else "se mantuvo prácticamente estable"
        return f"{nombre} {verbo} respecto de {ed_prev} ({'+' if v >= 0 else '−'}{pct(abs(v))}: {fmt(prev)} → {fmt(act)}){sig_txt}"
    sentido = "un aumento" if v > 0 else "una caída"
    if v > 0:  # concordancia de género con "aumento"
        inten = {"moderada": "moderado", "marcada": "marcado", "muy pronunciada": "muy pronunciado"}.get(inten, inten)
    return f"{nombre} registró {sentido} {inten} de {pct(abs(v))} frente a {ed_prev} ({fmt(prev)} → {fmt(act)}){sig_txt}"


def frase_variacion_pp(nombre: str, act, prev, ed_prev: str, z: float = np.nan) -> str:
    d = act - prev
    if not np.isfinite(d):
        return ""
    inten = _intensidad(abs(d), UMBRALES_PP)
    sig = calificar_significancia(z)
    sig_txt = f" ({sig})" if sig else ""
    if inten == "estable":
        return f"{nombre} se mantuvo estable en torno a {pct(act)} (en {ed_prev}: {pct(prev)}){sig_txt}"
    sentido = "aumentó" if d > 0 else "se redujo"
    return f"{nombre} {sentido} {pp(d)} respecto de {ed_prev}, de {pct(prev)} a {pct(act)}{sig_txt}"


# --------------------------------------------------------------------------- #
# Trayectorias
# --------------------------------------------------------------------------- #
def describir_trayectoria(serie: pd.Series, etiquetas: list[str], fmt, mayor_es_mejor: bool = True) -> dict:
    """Extrae los rasgos de una serie temporal por edición."""
    s = pd.Series(list(serie), index=etiquetas, dtype=float).dropna()
    out: dict = {"ok": len(s) >= 2}
    if len(s) < 2:
        return out
    out["ed_max"], out["max"] = s.idxmax(), s.max()
    out["ed_min"], out["min"] = s.idxmin(), s.min()
    out["promedio"] = s.mean()
    out["var_total"] = var_rel(s.iloc[-1], s.iloc[0])
    out["actual"] = s.iloc[-1]
    # Racha final
    difs = np.sign(s.diff().dropna().to_numpy())
    racha, signo = 0, difs[-1] if len(difs) else 0
    for d in difs[::-1]:
        if d == signo and d != 0:
            racha += 1
        else:
            break
    out["racha"], out["racha_signo"] = racha, signo
    out["mejora_final"] = (signo > 0) == mayor_es_mejor if signo != 0 else None
    out["sobre_promedio"] = s.iloc[-1] > s.mean()
    out["fmt"] = fmt
    return out


def frase_trayectoria(t: dict, nombre: str, ed_ini: str, ed_act: str) -> str:
    if not t.get("ok"):
        return ""
    f = t["fmt"]
    txt = (
        f"A lo largo de la serie, {nombre} alcanzó su máximo en {t['ed_max']} ({f(t['max'])}) "
        f"y su mínimo en {t['ed_min']} ({f(t['min'])})."
    )
    if t["racha"] >= 2:
        sentido = "subas" if t["racha_signo"] > 0 else "bajas"
        txt += f" Con {ed_act} acumula {t['racha']} ediciones consecutivas de {sentido}."
    v = t["var_total"]
    if np.isfinite(v):
        if abs(v) < 2:
            txt += f" Entre {ed_ini} y {ed_act} se mantiene en niveles similares a los del inicio de la serie."
        else:
            txt += f" Entre {ed_ini} y {ed_act} acumula una variación de {'+' if v > 0 else '−'}{pct(abs(v))}."
    pos = "por encima" if t["sobre_promedio"] else "por debajo"
    txt += f" El valor de {ed_act} se ubica {pos} del promedio de la serie ({f(t['promedio'])})."
    return txt


# --------------------------------------------------------------------------- #
# Secciones
# --------------------------------------------------------------------------- #
def _fila(tab: pd.DataFrame, ed: str) -> pd.Series:
    r = tab[tab["Edicion_Cat"] == ed]
    return r.iloc[0] if not r.empty else pd.Series(dtype=float)


def _z(tab, ed_a, ed_b, col) -> float:
    a, b = _fila(tab, ed_a), _fila(tab, ed_b)
    if a.empty or b.empty:
        return np.nan
    return z_dif(a[col], a.get(f"{col}_SE", 0), b[col], b.get(f"{col}_SE", 0))


def seccion_sintesis(d: dict) -> dict:
    tab, ea, ep, ei = d["tab"], d["ed_act"], d["ed_prev"], d["ed_ini"]
    a, p = _fila(tab, ea), _fila(tab, ep) if ep else pd.Series(dtype=float)
    campo = d["campo"].get(ea, "")
    intro = (
        f"Este informe presenta los resultados de la edición {ea} de la Encuesta de Percepción y Realidad Económica y "
        f"Social (EPRES) de Río Cuarto{f', relevada en {campo}' if campo else ''}, sobre una muestra de "
        f"{num(a['Casos_N'])} hogares"
    )
    n_prev = len(d["ediciones"]) - 1
    if ep:
        intro += (
            f", y los compara con {'la edición previa' if n_prev == 1 else f'las {n_prev} ediciones previas'} "
            f"({d['ediciones'][0]}{f' a {ep}' if n_prev > 1 else ''}; {num(d['n_total'])} casos en total)"
        )
    intro += f". Los ingresos se expresan en pesos constantes de {d['base_txt']}, deflactados con el {d['fuente_ipc']}."
    f = d.get("filtros")
    if f:
        intro += (
            f" <b>Atención: este informe corresponde a una selección filtrada de la base</b> ({f['resumen']}; "
            f"n = {f['n_txt']} de {f['n_total_txt']} casos, {pct(f['pct'])} del total). Todas las cifras, comparaciones "
            f"y conclusiones se refieren a ese subconjunto y no a la totalidad de los hogares relevados."
        )

    hallazgos = []
    if ep:
        # Ingreso
        v_ing = var_rel(a["IngFam_Med"], p["IngFam_Med"])
        z_ing = _z(tab, ea, ep, "IngFam_Med")
        dir_ing = "creció" if v_ing > 0 else "cayó"
        txt = (
            f"<b>Ingreso familiar real.</b> La mediana {dir_ing} {pct(abs(v_ing))} respecto de {ep} y se ubicó en "
            f"{pesos(a['IngFam_Med'])}"
        )
        txt += ". El cambio es estadísticamente significativo." if es_significativo(z_ing) else ", aunque el cambio no es estadísticamente significativo."
        hallazgos.append(txt)
        # Vulnerabilidad
        dv = a["Vuln"] - p["Vuln"]
        z_v = _z(tab, ea, ep, "Vuln")
        if abs(var_rel(a["Vuln"], p["Vuln"])) < 2:
            mov = "se mantuvo estable"
        else:
            mov = "mejoró" if dv < 0 else "empeoró"
        hallazgos.append(
            f"<b>Vulnerabilidad económica.</b> El índice medio {mov} ({num(p['Vuln'], 2)} → {num(a['Vuln'], 2)} puntos "
            f"sobre {ESCALA_VULNERABILIDAD}). El {pct(a['PctVuln_sin'])} de los hogares no presenta ningún indicador de vulnerabilidad"
            + (". La variación es significativa." if es_significativo(z_v) else ".")
        )
        # Solvencia
        ds = a["Solv"] - p["Solv"]
        z_s = _z(tab, ea, ep, "Solv")
        mov_s = "se mantuvo estable" if abs(var_rel(a["Solv"], p["Solv"])) < 2 else ("mejoró" if ds > 0 else "se deterioró")
        hallazgos.append(
            f"<b>Solvencia del hogar.</b> El índice {mov_s} ({num(p['Solv'], 2)} → {num(a['Solv'], 2)} puntos sobre {ESCALA_SOLVENCIA}). "
            f"El {pct(a['PctSolv_media'] + a['PctSolv_alta'])} de los hogares se ubica en los estratos de solvencia media o alta"
            + (". La variación es significativa." if es_significativo(z_s) else ".")
        )
    # Trayectoria larga
    t_ing = describir_trayectoria(tab["IngFam_Med"], tab["Edicion_Cat"].tolist(), pesos)
    if t_ing.get("ok"):
        v_tot = t_ing["var_total"]
        hallazgos.append(
            f"<b>Perspectiva de la serie.</b> Frente a {ei}, el ingreso familiar mediano real está "
            f"{pct(abs(v_tot))} {'por encima' if v_tot > 0 else 'por debajo'}. El piso de la serie se registró en "
            f"{t_ing['ed_min']} ({pesos(t_ing['min'])})."
        )
    # Brecha de género
    g = d["genero_act"]
    if not g.empty and {"Mujer", "Varón"} <= set(g["s1p2_GeneroEnc"]):
        m = g.set_index("s1p2_GeneroEnc").loc["Mujer"]
        v = g.set_index("s1p2_GeneroEnc").loc["Varón"]
        br = var_rel(m["IngInd_Med"], v["IngInd_Med"])
        if np.isfinite(br):
            hallazgos.append(
                f"<b>Brecha de género.</b> En {ea}, la mediana del ingreso individual de las mujeres es "
                f"{pct(abs(br))} {'inferior' if br < 0 else 'superior'} a la de los varones."
            )
    return {"titulo": "Síntesis ejecutiva", "parrafos": [intro], "hallazgos": hallazgos}


def seccion_ingresos(d: dict) -> dict:
    tab, ea, ep, ei = d["tab"], d["ed_act"], d["ed_prev"], d["ed_ini"]
    a, p = _fila(tab, ea), _fila(tab, ep) if ep else pd.Series(dtype=float)
    pars = []
    if ep:
        pars.append(
            frase_variacion_relativa(
                "En la edición " + ea + ", la mediana ponderada del ingreso familiar real",
                a["IngFam_Med"], p["IngFam_Med"], ep, z=_z(tab, ea, ep, "IngFam_Med"),
            )
            + ". "
            + frase_variacion_relativa("La media", a["IngFam_Media"], p["IngFam_Media"], ep, z=_z(tab, ea, ep, "IngFam_Media"))
            + "."
        )
    t = describir_trayectoria(tab["IngFam_Med"], tab["Edicion_Cat"].tolist(), pesos)
    pars.append(frase_trayectoria(t, "la mediana del ingreso familiar real", ei, ea))

    # Asimetría de la distribución (media / mediana)
    ratio_act = a["IngFam_Media"] / a["IngFam_Med"] if a["IngFam_Med"] else np.nan
    ratios = (tab["IngFam_Media"] / tab["IngFam_Med"]).replace([np.inf, -np.inf], np.nan)
    if np.isfinite(ratio_act):
        if ep:
            ratio_prev = p["IngFam_Media"] / p["IngFam_Med"]
            mov = (
                "se amplió" if ratio_act - ratio_prev > 0.03 else "se redujo" if ratio_act - ratio_prev < -0.03 else "se mantuvo"
            )
            comp = f". Frente a {ep} ({num(ratio_prev, 2)}), la distancia entre media y mediana {mov}"
        else:
            comp = ""
        pars.append(
            f"El cociente media/mediana, que aproxima la asimetría de la distribución, es de {num(ratio_act, 2)} en {ea}. "
            f"Un valor mayor que 1 indica que los ingresos altos elevan el promedio por encima del hogar típico{comp}"
            + (
                f", lo que sugiere {'mayor' if mov == 'se amplió' else 'menor'} concentración en la parte alta de la distribución."
                if ep and mov != "se mantuvo"
                else "."
            )
            + (f" El promedio del cociente en la serie es {num(ratios.mean(), 2)}." if len(ratios.dropna()) > 1 else "")
        )
    # Ingreso individual y per cápita
    if ep:
        txt = frase_variacion_relativa(
            "La mediana del ingreso individual real (ponderador poblacional)",
            a["IngInd_Med"], p["IngInd_Med"], ep, z=_z(tab, ea, ep, "IngInd_Med"),
        )
        if "IngPC_Media" in a and np.isfinite(a.get("IngPC_Media", np.nan)):
            txt += (
                ". "
                + frase_variacion_relativa(
                    "El ingreso familiar per cápita medio", a["IngPC_Media"], p["IngPC_Media"], ep,
                    z=_z(tab, ea, ep, "IngPC_Media"),
                    femenino=False,
                )
            )
        pars.append(txt + ".")
    return {"titulo": "Ingresos reales de los hogares", "parrafos": [x for x in pars if x], "graficos": ["ingreso_real", "ingreso_media"]}


def seccion_vulnerabilidad(d: dict) -> dict:
    tab, ea, ep, ei = d["tab"], d["ed_act"], d["ed_prev"], d["ed_ini"]
    a, p = _fila(tab, ea), _fila(tab, ep) if ep else pd.Series(dtype=float)
    f2 = lambda x: f"{num(x, 2)} pts"
    pars = []
    if ep:
        dv = var_rel(a["Vuln"], p["Vuln"])
        lectura = (
            "lo que implica una menor exposición promedio de los hogares a tensiones económicas"
            if dv < -2
            else "lo que implica una mayor exposición promedio de los hogares a tensiones económicas"
            if dv > 2
            else "sin cambios relevantes en la exposición promedio de los hogares"
        )
        pars.append(
            frase_variacion_relativa(
                f"El Índice de Vulnerabilidad Económica (escala 0–{ESCALA_VULNERABILIDAD})", a["Vuln"], p["Vuln"], ep,
                fmt=f2, z=_z(tab, ea, ep, "Vuln"), femenino=False,
            )
            + f", {lectura}."
        )
        frases = [
            frase_variacion_pp("la proporción de hogares sin vulnerabilidad (0 pts)", a["PctVuln_sin"], p["PctVuln_sin"], ep,
                               z=_z(tab, ea, ep, "PctVuln_sin")),
            frase_variacion_pp("la de hogares en vulnerabilidad intermedia o alta (3 pts o más)",
                               a["PctVuln_intermedia"] + a["PctVuln_alta"], p["PctVuln_intermedia"] + p["PctVuln_alta"], ep),
        ]
        pars.append(f"En la distribución por estratos, {frases[0]}, mientras que {frases[1]}.")
    if not ep:
        pars.append(f"En {ea}, el Índice de Vulnerabilidad Económica promedia {f2(a['Vuln'])} sobre {ESCALA_VULNERABILIDAD} y el {pct(a['PctVuln_sin'])} de los hogares no presenta ningún indicador de vulnerabilidad.")
    pars.append(
        f"En {ea}, el {pct(a['PctVuln_baja'])} de los hogares se ubica en vulnerabilidad baja (1–2 pts), "
        f"el {pct(a['PctVuln_intermedia'])} en intermedia (3–5 pts) y el {pct(a['PctVuln_alta'])} en alta "
        f"(6–{ESCALA_VULNERABILIDAD} pts). La vulnerabilidad baja concentra a la mayoría de los hogares y suele "
        f"responder a un único componente, típicamente la dificultad para cubrir gastos o la recepción de alguna ayuda."
    )
    t = describir_trayectoria(tab["Vuln"], tab["Edicion_Cat"].tolist(), f2, mayor_es_mejor=False)
    pars.append(frase_trayectoria(t, "el índice de vulnerabilidad", ei, ea))
    return {"titulo": "Vulnerabilidad económica", "parrafos": [x for x in pars if x], "graficos": ["vulnerabilidad", "estratos_vuln"]}


def seccion_solvencia(d: dict) -> dict:
    tab, ea, ep, ei = d["tab"], d["ed_act"], d["ed_prev"], d["ed_ini"]
    a, p = _fila(tab, ea), _fila(tab, ep) if ep else pd.Series(dtype=float)
    f2 = lambda x: f"{num(x, 2)} pts"
    pars = []
    if ep:
        pars.append(
            frase_variacion_relativa(
                f"El Índice de Solvencia del Hogar (escala 0–{ESCALA_SOLVENCIA})", a["Solv"], p["Solv"], ep,
                fmt=f2, z=_z(tab, ea, ep, "Solv"), femenino=False,
            )
            + "."
        )
        pars.append(
            "Por estratos, "
            + frase_variacion_pp("la solvencia alta (11 pts o más)", a["PctSolv_alta"], p["PctSolv_alta"], ep, z=_z(tab, ea, ep, "PctSolv_alta"))
            + ", "
            + frase_variacion_pp("la solvencia media", a["PctSolv_media"], p["PctSolv_media"], ep, z=_z(tab, ea, ep, "PctSolv_media"))
            + " y "
            + frase_variacion_pp("la solvencia baja (0–5 pts)", a["PctSolv_baja"], p["PctSolv_baja"], ep, z=_z(tab, ea, ep, "PctSolv_baja"))
            + "."
        )
    if not ep:
        pars.append(
            f"En {ea}, el Índice de Solvencia del Hogar promedia {f2(a['Solv'])} sobre {ESCALA_SOLVENCIA}: el {pct(a['PctSolv_alta'])} de los "
            f"hogares se ubica en solvencia alta, el {pct(a['PctSolv_media'])} en media y el {pct(a['PctSolv_baja'])} en baja."
        )
    t = describir_trayectoria(tab["Solv"], tab["Edicion_Cat"].tolist(), f2)
    pars.append(frase_trayectoria(t, "el índice de solvencia", ei, ea))
    # Coherencia entre indicadores
    if ep:
        dv, ds = a["Vuln"] - p["Vuln"], a["Solv"] - p["Solv"]
        if dv < 0 and ds > 0:
            pars.append("Ambos índices se movieron en la misma dirección: menor vulnerabilidad y mayor solvencia. Esto indica una mejora generalizada de la situación material de los hogares.")
        elif dv > 0 and ds < 0:
            pars.append("Ambos índices señalan un deterioro: aumentó la vulnerabilidad y cayó la solvencia, lo que configura un empeoramiento generalizado de la situación material de los hogares.")
        else:
            pars.append("Los dos índices muestran señales mixtas. Esto sugiere que los cambios en las tensiones económicas cotidianas no se trasladaron en la misma medida al respaldo patrimonial y financiero de los hogares.")
    return {"titulo": "Solvencia del hogar", "parrafos": [x for x in pars if x], "graficos": ["solvencia", "estratos_solv"]}


def _texto_incidencias(mat: pd.DataFrame, ea: str, ep: str | None, que: str) -> list[str]:
    if mat is None or mat.empty or ea not in mat.columns:
        return []
    act = mat[ea].sort_values(ascending=False)
    top = [f"{c.lower()} ({pct(v)})" for c, v in act.head(3).items()]
    pars = [f"En {ea}, {que} más extendidas entre los hogares fueron {_lista(top)}."]
    if ep and ep in mat.columns:
        dif = (mat[ea] - mat[ep]).dropna()
        dif = dif[dif.abs() >= 1].sort_values(key=lambda s: s.abs(), ascending=False)
        if not dif.empty:
            cambios = [
                f"{c.lower()} ({'+' if v > 0 else '−'}{pp(v)})" for c, v in dif.head(3).items()
            ]
            pars.append(f"Los cambios más relevantes respecto de {ep} se observan en {_lista(cambios)}.")
        else:
            pars.append(f"Ningún concepto varió más de 1 p.p. respecto de {ep}.")
    return pars


def seccion_fuentes(d: dict) -> dict:
    ea, ep = d["ed_act"], d["ed_prev"]
    pars = _texto_incidencias(d["fuentes"], ea, ep, "las fuentes de ingreso")
    pars += _texto_incidencias(d["ajuste"], ea, ep, "las estrategias de ajuste y ayudas")
    aj = d["ajuste"]
    if aj is not None and not aj.empty and ea in aj.columns:
        maximo = aj[ea].max()
        pars.append(
            f"Las estrategias de ajuste financiero (refinanciamiento, descapitalización y endeudamiento) reflejan respuestas "
            f"de los hogares ante restricciones presupuestarias. La más frecuente alcanza al {pct(maximo)} de los hogares en {ea}."
        )
    return {"titulo": "Fuentes de ingreso y estrategias de ajuste", "parrafos": pars, "graficos": ["fuentes", "ajuste"]}


def seccion_brechas(d: dict) -> dict:
    ea = d["ed_act"]
    pars = []
    g = d["genero_act"]
    gt = d["genero_total"]
    if not g.empty and {"Mujer", "Varón"} <= set(g["s1p2_GeneroEnc"]):
        gi = g.set_index("s1p2_GeneroEnc")
        m, v = gi.loc["Mujer"], gi.loc["Varón"]
        br = var_rel(m["IngInd_Med"], v["IngInd_Med"])
        z = z_dif(m["IngInd_Med"], m["IngInd_Med_SE"], v["IngInd_Med"], v["IngInd_Med_SE"])
        txt = (
            f"<b>Género.</b> En {ea}, la mediana del ingreso individual real es de {pesos(m['IngInd_Med'])} para las mujeres "
            f"(n={num(m['Casos_N'])}) y de {pesos(v['IngInd_Med'])} para los varones (n={num(v['Casos_N'])}). La brecha es de "
            f"{pct(abs(br))} ({calificar_significancia(z)})."
        )
        if not gt.empty and {"Mujer", "Varón"} <= set(gt["s1p2_GeneroEnc"]):
            gti = gt.set_index("s1p2_GeneroEnc")
            br_t = var_rel(gti.loc["Mujer", "IngInd_Med"], gti.loc["Varón", "IngInd_Med"])
            txt += f" En el acumulado de la serie la brecha es de {pct(abs(br_t))}"
            txt += ", lo que indica que en esta edición es más amplia que el promedio." if abs(br) > abs(br_t) + 2 else (
                ", lo que indica que en esta edición es más estrecha que el promedio." if abs(br) < abs(br_t) - 2 else ", en línea con lo observado en esta edición."
            )
        txt += (
            f" La vulnerabilidad media es de {num(m['Vuln'], 2)} pts en hogares con respondente mujer y de "
            f"{num(v['Vuln'], 2)} pts con respondente varón."
        )
        pars.append(txt)

    e = d["edad_total"]
    if not e.empty:
        ei = e.set_index("Tramo_Amplio")
        t_max, t_min = ei["IngFam_Med"].idxmax(), ei["IngFam_Med"].idxmin()
        v_max, v_min = ei["Vuln"].idxmax(), ei["Vuln"].idxmin()
        veces = ei.loc[t_max, "IngFam_Med"] / ei.loc[t_min, "IngFam_Med"]
        pars.append(
            f"<b>Edad.</b> En el acumulado de la serie (para reunir casos suficientes por tramo), el ingreso familiar mediano real "
            f"es máximo en el tramo de {t_max} ({pesos(ei.loc[t_max, 'IngFam_Med'])}) y mínimo en el de {t_min} "
            f"({pesos(ei.loc[t_min, 'IngFam_Med'])}): el primero equivale a {num(veces, 2)} veces el segundo. La vulnerabilidad "
            f"más alta se registra en el tramo de {v_max} ({num(ei.loc[v_max, 'Vuln'], 2)} pts) y la más baja en el de "
            f"{v_min} ({num(ei.loc[v_min, 'Vuln'], 2)} pts)."
        )

    c = d["clase_total"]
    if c is not None and not c.empty and len(c) >= 2:
        ci = c.set_index("Clase")
        primera, ultima = ci.index[0], ci.index[-1]
        gradiente = ci["Vuln_Eco_Pond"].is_monotonic_increasing
        pars.append(
            f"<b>Clase social autopercibida.</b> En el acumulado, la vulnerabilidad media va de {num(ci.loc[primera, 'Vuln_Eco_Pond'], 2)} pts "
            f"en la clase {primera.lower()} a {num(ci.loc[ultima, 'Vuln_Eco_Pond'], 2)} pts en la clase {ultima.lower()}, y la solvencia "
            f"de {num(ci.loc[primera, 'Solvencia_Pond'], 2)} a {num(ci.loc[ultima, 'Solvencia_Pond'], 2)} pts. "
            + (
                "El gradiente es monótono: la percepción de clase acompaña de forma consistente la situación material medida."
                if gradiente
                else "El gradiente no es monótono, lo que indica que la autopercepción de clase no siempre se corresponde con la situación material medida."
            )
        )
    return {"titulo": "Brechas sociodemográficas", "parrafos": pars, "graficos": ["genero", "edad", "clase", "clase_solv"]}


def seccion_metodologia(d: dict) -> dict:
    tab = d["tab"]
    detalle = "; ".join(
        f"{r.Edicion_Cat}: {num(r.Casos_N)}" + (f" ({d['campo'][r.Edicion_Cat]})" if d["campo"].get(r.Edicion_Cat) else "")
        for r in tab.itertuples()
    )
    pars = []
    f = d.get("filtros")
    if f:
        lineas = "; ".join(f"{x['dimension'].lower()}: {x['texto']}" for x in f["detalle"])
        pars.append(
            f"<b>Filtros aplicados.</b> Las estimaciones se calcularon sobre el subconjunto que cumple los siguientes criterios: "
            f"{lineas}. El subconjunto reúne {f['n_txt']} de los {f['n_total_txt']} registros de la base ({pct(f['pct'])}). "
            f"Los ponderadores no se recalibran al filtrar, por lo que los resultados describen a los hogares de ese "
            f"subconjunto y no deben leerse como representativos del total de la población. Con menos casos, los errores "
            f"estándar aumentan y más variaciones quedan dentro del margen de error muestral."
        )
    pars += [
        f"<b>Muestra.</b> La base{' filtrada' if f else ' consolidada'} reúne {num(d['n_total'])} registros distribuidos en {len(d['ediciones'])} {'edición' if len(d['ediciones']) == 1 else 'ediciones'} "
        f"({detalle}). Las estimaciones de hogar usan el ponderador PONDH y las de ingreso individual, el ponderador PONDPGE.",
        f"<b>Ingresos.</b> Los ingresos declarados por tramo se imputan al punto medio del intervalo y se deflactan al mes de "
        f"relevamiento de cada edición con el {d['fuente_ipc']}. Se expresan en pesos constantes de {d['base_txt']}.",
        f"<b>Índice de Vulnerabilidad Económica (0–{ESCALA_VULNERABILIDAD}).</b> Suma tres componentes: ahorro (1 pt si no les "
        f"alcanza y tienen dificultades), hambre (2 pts ante falta de alimentos) y ayuda económica (1 pt por cada plan social o ayuda "
        f"de allegados, hasta 5 pts). Estratos: sin vulnerabilidad (0), baja (1–2), intermedia (3–5) y alta (6–{ESCALA_VULNERABILIDAD}).",
        f"<b>Índice de Solvencia del Hogar (0–{ESCALA_SOLVENCIA}).</b> Suma equipamiento y conectividad (hasta 8 pts), movilidad "
        f"(0 a 3 pts según cantidad de autos), servicio doméstico (1 pt) y ausencia de ajuste financiero negativo (1 pt por cada "
        f"respuesta negativa en descapitalización, refinanciamiento y endeudamiento). Estratos: baja (0–5), media (6–10) y alta (11–{ESCALA_SOLVENCIA}).",
        "<b>Significatividad.</b> Los errores estándar de medias y proporciones se aproximan con el tamaño muestral efectivo de Kish "
        "(n<sub>ef</sub> = (Σw)²/Σw²), y los de las medianas, por bootstrap (300 réplicas con semilla fija, para que el resultado sea "
        "reproducible). Una diferencia entre ediciones se informa como significativa cuando |z| ≥ 1,96. Con alrededor de 300 casos "
        "por edición, variaciones moderadas pueden quedar dentro del margen de error muestral.",
        "<b>Redacción automática.</b> El texto de este informe se genera con reglas fijas a partir de los datos. Una variación relativa "
        "menor a 2% se describe como estabilidad, entre 2% y 5% como leve, entre 5% y 10% como moderada, entre 10% y 20% como marcada "
        "y de 20% o más como muy pronunciada.",
    ]
    return {"titulo": "Notas metodológicas", "parrafos": pars}


def construir_narrativa(d: dict) -> list[dict]:
    return [
        seccion_sintesis(d),
        seccion_ingresos(d),
        seccion_vulnerabilidad(d),
        seccion_solvencia(d),
        seccion_fuentes(d),
        seccion_brechas(d),
        seccion_metodologia(d),
    ]
