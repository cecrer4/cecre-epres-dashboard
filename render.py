"""
Arma el HTML del informe con la plantilla `templates/informe.html` y lo convierte
a PDF A4 con Chrome en modo headless (el mismo motor que dibuja la app en el navegador).
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.informe.datos import construir_datos_informe
from src.informe.graficos_informe import figura_a_html, figuras_informe
from src.informe.narrativa import construir_narrativa, num, pct, pesos, var_rel

RAIZ = Path(__file__).resolve().parents[2]
CARPETA_PLANTILLAS = RAIZ / "templates"
FUENTE_TTF = RAIZ / "assets" / "fonts" / "PlusJakartaSans.ttf"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]


def _fuente_base64() -> str:
    return base64.b64encode(FUENTE_TTF.read_bytes()).decode("ascii") if FUENTE_TTF.exists() else ""


def _kpis(d: dict) -> list[dict]:
    tab, ea, ep = d["tab"], d["ed_act"], d["ed_prev"]
    a = tab[tab["Edicion_Cat"] == ea].iloc[0]
    p = tab[tab["Edicion_Cat"] == ep].iloc[0] if ep else None

    def delta(col, mayor_es_mejor=True, modo="rel"):
        if p is None:
            return None
        if modo == "rel":
            v = var_rel(a[col], p[col])
            txt = f"{'+' if v >= 0 else '−'}{pct(abs(v))} vs {ep}"
        else:
            v = a[col] - p[col]
            txt = f"{'+' if v >= 0 else '−'}{num(abs(v), 1)} p.p. vs {ep}"
        estable = abs(v) < (2 if modo == "rel" else 1)
        clase = "neutro" if estable else ("bueno" if (v > 0) == mayor_es_mejor else "malo")
        return {"txt": txt, "clase": clase, "flecha": "→" if estable else ("▲" if v > 0 else "▼")}

    return [
        {"etiqueta": "Ingreso familiar mediano real", "valor": pesos(a["IngFam_Med"]), "delta": delta("IngFam_Med")},
        {"etiqueta": f"Vulnerabilidad media (0–{ESCALA_VULNERABILIDAD})", "valor": num(a["Vuln"], 2), "delta": delta("Vuln", False)},
        {"etiqueta": "Hogares sin vulnerabilidad", "valor": pct(a["PctVuln_sin"]), "delta": delta("PctVuln_sin", True, "pp")},
        {"etiqueta": f"Solvencia media (0–{ESCALA_SOLVENCIA})", "valor": num(a["Solv"], 2), "delta": delta("Solv")},
    ]


def _tabla_anexo(d: dict) -> dict:
    tab = d["tab"]
    filas = []
    for r in tab.itertuples():
        filas.append([
            r.Edicion_Cat, num(r.Casos_N), pesos(r.IngFam_Med), pesos(r.IngFam_Media), pesos(r.IngInd_Med),
            num(r.Vuln, 2), pct(r.PctVuln_sin), num(r.Solv, 2), pct(r.PctSolv_media + r.PctSolv_alta),
        ])
    return {
        "encabezados": ["Edición", "Casos", "Ing. fam. mediano", "Ing. fam. medio", "Ing. ind. mediano",
                        f"Vulnerab. (0–{ESCALA_VULNERABILIDAD})", "Sin vulnerab.", f"Solvencia (0–{ESCALA_SOLVENCIA})", "Solv. media+alta"],
        "filas": filas,
    }


def _tabla_incidencias(mat: pd.DataFrame) -> dict | None:
    if mat is None or mat.empty:
        return None
    return {
        "encabezados": ["Concepto"] + list(mat.columns),
        "filas": [[c] + [pct(v) for v in fila] for c, fila in mat.iterrows()],
    }


def _tabla_errores(d: dict) -> dict:
    tab = d["tab"]
    return {
        "encabezados": ["Edición", "Ing. fam. mediano ± EE", "Vulnerabilidad ± EE", "Solvencia ± EE", "% sin vulnerab. ± EE"],
        "filas": [
            [r.Edicion_Cat, f"{pesos(r.IngFam_Med)} ± {pesos(r.IngFam_Med_SE)}", f"{num(r.Vuln, 2)} ± {num(r.Vuln_SE, 2)}",
             f"{num(r.Solv, 2)} ± {num(r.Solv_SE, 2)}", f"{pct(r.PctVuln_sin)} ± {num(r.PctVuln_sin_SE, 1)}"]
            for r in tab.itertuples()
        ],
    }


def construir_html(
    df_proc: pd.DataFrame,
    meta: dict | None = None,
    titulo_extra: str = "",
    marca_agua: str = "",
    filtros: dict | None = None,
) -> str:
    """HTML completo y autocontenido del informe. `filtros` sale de datos.describir_filtros()."""
    d = construir_datos_informe(df_proc, meta, filtros=filtros)
    if d["filtros"] and not titulo_extra:
        titulo_extra = "selección filtrada"
    secciones = construir_narrativa(d)
    figs = figuras_informe(df_proc, d)

    graficos_html, requiere_plotlyjs = {}, False
    for clave, (fig, pie) in figs.items():
        html, es_svg = figura_a_html(fig)
        requiere_plotlyjs |= not es_svg
        graficos_html[clave] = {"html": html, "pie": pie}

    plotlyjs = ""
    if requiere_plotlyjs:
        from plotly.offline import get_plotlyjs
        plotlyjs = get_plotlyjs()

    hoy = date.today()
    env = Environment(loader=FileSystemLoader(CARPETA_PLANTILLAS), autoescape=select_autoescape(["html"]))
    plantilla = env.get_template("informe.html")
    css = (CARPETA_PLANTILLAS / "informe.css").read_text(encoding="utf-8")
    for k, v in PALETA.items():
        css = css.replace(f"__{k.upper()}__", v)

    return plantilla.render(
        css=css,
        fuente_b64=_fuente_base64(),
        plotlyjs=plotlyjs,
        d=d,
        filtros=d["filtros"],
        titulo_extra=titulo_extra,
        marca_agua=marca_agua,
        fecha=f"{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}",
        campo_act=d["campo"].get(d["ed_act"], ""),
        kpis=_kpis(d),
        sintesis=secciones[0],
        secciones=secciones[1:-1],
        metodologia=secciones[-1],
        graficos=graficos_html,
        anexo=_tabla_anexo(d),
        anexo_errores=_tabla_errores(d),
        anexo_fuentes=_tabla_incidencias(d["fuentes"]),
        anexo_ajuste=_tabla_incidencias(d["ajuste"]),
        escala_vuln=ESCALA_VULNERABILIDAD,
        escala_solv=ESCALA_SOLVENCIA,
    )


# --------------------------------------------------------------------------- #
# HTML -> PDF con Chrome headless
# --------------------------------------------------------------------------- #
def encontrar_chrome() -> str | None:
    candidatos = [os.environ.get("CHROME_PATH"), "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"]
    for c in candidatos:
        if c and (shutil.which(c) or Path(c).exists()):
            return shutil.which(c) or c
    try:  # Chrome que descarga kaleido con `plotly_get_chrome`
        import choreographer.utils  # type: ignore

        ruta = choreographer.utils.get_browser_path()  # pragma: no cover
        if ruta:
            return str(ruta)
    except Exception:
        pass
    return None


def html_a_pdf(html: str, salida_pdf: str | Path) -> Path:
    chrome = encontrar_chrome()
    if chrome is None:
        raise RuntimeError("No se encontró Chrome/Chromium para generar el PDF (definí CHROME_PATH).")
    salida_pdf = Path(salida_pdf).resolve()
    salida_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        ruta_html = Path(tmp) / "informe.html"
        ruta_html.write_text(html, encoding="utf-8")
        cmd = [
            chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
            "--no-pdf-header-footer", "--run-all-compositor-stages-before-draw", "--virtual-time-budget=20000",
            f"--user-data-dir={tmp}/perfil", f"--print-to-pdf={salida_pdf}", ruta_html.as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if not salida_pdf.exists() or salida_pdf.stat().st_size == 0:
            raise RuntimeError(f"Chrome no generó el PDF.\n{res.stderr[-2000:]}")
    return salida_pdf


def generar_pdf(df_proc: pd.DataFrame, meta: dict | None, salida_pdf: str | Path, **kwargs) -> Path:
    return html_a_pdf(construir_html(df_proc, meta, **kwargs), salida_pdf)
