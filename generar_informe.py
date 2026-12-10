"""
Genera el informe técnico EPRES en PDF (y su versión HTML) a partir de la base en data/.

Uso:
    python generar_informe.py                 # usa la API del INDEC (INDEC_TOKEN)
    python generar_informe.py --ipc-csv x.csv # usa una serie IPC guardada (columnas periodo, ipc)

Salidas en informes/:
    Informe_EPRES_<edición>.pdf   (una por edición)
    Informe_EPRES_ultimo.pdf      (copia del más reciente, la que descarga la app)
    Informe_EPRES_ultimo.html
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

import pandas as pd

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.procesamiento import procesar_base_epres
from src.informe.render import construir_html, html_a_pdf

CARPETA_SALIDA = Path("informes")
IPC_CACHE = Path("informes") / "ipc_pampeana_cache.csv"  # fuera de data/: el cargador toma el último .xlsx/.csv de esa carpeta


def obtener_ipc(ruta_csv: str | None, region: str) -> pd.DataFrame:
    if ruta_csv:
        return pd.read_csv(ruta_csv, dtype={"periodo": str})
    try:
        df_ipc = obtener_serie_ipc(region=region)
        IPC_CACHE.parent.mkdir(exist_ok=True)
        df_ipc.to_csv(IPC_CACHE, index=False)  # respaldo por si la API falla la próxima vez
        return df_ipc
    except Exception as exc:
        if IPC_CACHE.exists():
            print(f"[aviso] API del INDEC no disponible ({exc}). Uso la copia guardada en {IPC_CACHE}.")
            return pd.read_csv(IPC_CACHE, dtype={"periodo": str})
        raise


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ipc-csv", help="CSV con la serie IPC (columnas periodo, ipc) en lugar de la API")
    ap.add_argument("--region", default=os.environ.get("INDEC_REGION", "Pampeana"))
    ap.add_argument("--salida", default=str(CARPETA_SALIDA))
    ap.add_argument("--marca-agua", default="", help="Texto de marca de agua (por ejemplo, BORRADOR)")
    args = ap.parse_args()

    df_raw = cargar_base_desde_data()
    if df_raw.empty:
        print("No hay base en data/.")
        return 1
    df_ipc = obtener_ipc(args.ipc_csv, args.region)
    df_proc, meta = procesar_base_epres(df_raw, df_ipc, region_ipc=args.region)

    html = construir_html(df_proc, meta, marca_agua=args.marca_agua)
    ed_act = [str(e) for e in df_proc["Edicion_Cat"].cat.categories if (df_proc["Edicion_Cat"].astype(str) == str(e)).any()][-1]

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "Informe_EPRES_ultimo.html").write_text(html, encoding="utf-8")
    pdf = html_a_pdf(html, salida / f"Informe_EPRES_{ed_act}.pdf")
    shutil.copyfile(pdf, salida / "Informe_EPRES_ultimo.pdf")
    print(f"Informe generado: {pdf} ({pdf.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
