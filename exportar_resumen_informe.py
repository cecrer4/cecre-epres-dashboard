from __future__ import annotations

from pathlib import Path
import pandas as pd

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD
from src.metricas_eda import (
    construir_tabulado,
    distribucion_niveles_por_edicion,
    estrategias_ajuste_ponderadas,
    fuentes_ingreso_ponderadas,
    resumen_indicadores,
    resumen_por_clase_social,
    serie_por_dimension_edicion,
)
from src.procesamiento import procesar_base_epres


def _safe_tabulado(df: pd.DataFrame, col: str) -> pd.DataFrame:
    if col not in df.columns:
        return pd.DataFrame()
    return construir_tabulado(df, col, observed=True)


def _safe_serie_edicion(df: pd.DataFrame, col_dim: str, col_val: str) -> pd.DataFrame:
    if col_dim not in df.columns or col_val not in df.columns:
        return pd.DataFrame()
    return serie_por_dimension_edicion(df, col_dim, col_val)


def generar_resumen_txt(
    ruta_salida: str = "resumen_para_informe.txt",
    sheet_name: str | None = None,
    token_indec: str | None = None,
    region_indec: str = "Pampeana",
) -> Path:
    df_raw = cargar_base_desde_data(sheet_name=sheet_name)
    if df_raw.empty:
        raise RuntimeError("No se encontró ninguna base cargada en la carpeta data/.")

    df_ipc = obtener_serie_ipc(token=token_indec, region=region_indec)
    df_proc, meta = procesar_base_epres(df_raw, df_ipc, region_ipc=region_indec)

    resumen = resumen_indicadores(df_proc)
    df_tab = _safe_tabulado(df_proc, "Edicion_Cat")
    df_dist_solv = (
        distribucion_niveles_por_edicion(df_proc, "Estrato_Solvencia")
        if "Estrato_Solvencia" in df_proc.columns
        else pd.DataFrame()
    )
    df_fuentes = fuentes_ingreso_ponderadas(df_proc)
    df_ajuste = estrategias_ajuste_ponderadas(df_proc)
    df_cls = resumen_por_clase_social(df_proc)
    df_gen = _safe_tabulado(df_proc, "s1p2_GeneroEnc")
    df_edad = _safe_tabulado(df_proc, "EdadEncIntervalo")
    df_ing_gen = _safe_serie_edicion(df_proc, "s1p2_GeneroEnc", "Ing_Ind_Real")
    df_ing_edad = _safe_serie_edicion(df_proc, "EdadEncIntervalo", "Ing_Fam_Real")

    bloques: list[str] = [
        "=== RESUMEN EPRES - CECRE (PARA ACTUALIZACIÓN DE INFORME) ===",
        f"Escala Vulnerabilidad: 0-{ESCALA_VULNERABILIDAD} | Escala Solvencia: 0-{ESCALA_SOLVENCIA}",
        f"Metadatos procesamiento: {meta}",
        "\n--- 1. INDICADORES CLAVE (RESUMEN GLOBAL Y ÚLTIMA EDICIÓN) ---",
    ]
    for k, v in resumen.items():
        bloques.append(f"{k}: {v}")

    secciones = [
        ("--- 2. TRAYECTORIA POR EDICIÓN ---", df_tab),
        ("--- 3. DISTRIBUCIÓN POR ESTRATO DE SOLVENCIA (% PONDH) ---", df_dist_solv),
        (
            "--- 4. FUENTES DE INGRESO DEL HOGAR (% PONDH ACUMULADO) ---",
            df_fuentes.sort_values("Pct", ascending=False) if not df_fuentes.empty else df_fuentes,
        ),
        (
            "--- 5. ESTRATEGIAS DE AJUSTE O AYUDA (% PONDH ACUMULADO) ---",
            df_ajuste.sort_values("Pct", ascending=False) if not df_ajuste.empty else df_ajuste,
        ),
        ("--- 6. DESAGREGACIÓN POR GÉNERO (ACUMULADO) ---", df_gen),
        ("--- 7. INGRESO INDIVIDUAL REAL POR GÉNERO Y EDICIÓN ---", df_ing_gen),
        ("--- 8. DESAGREGACIÓN POR TRAMO ETARIO (ACUMULADO) ---", df_edad),
        ("--- 9. INGRESO FAMILIAR REAL POR TRAMO ETARIO Y EDICIÓN ---", df_ing_edad),
        ("--- 10. VALIDACIÓN POR CLASE SOCIAL AUTOPERCIBIDA ---", df_cls),
    ]

    for titulo, tabla in secciones:
        bloques.append(f"\n{titulo}")
        if tabla is None or tabla.empty:
            bloques.append("(Sin datos o columna no disponible en la base)")
        else:
            bloques.append(tabla.to_string(index=False))

    salida = Path(ruta_salida)
    salida.write_text("\n".join(bloques), encoding="utf-8")
    return salida


if __name__ == "__main__":
    archivo = generar_resumen_txt()
    print(f"Resumen exportado correctamente en: {archivo.resolve()}")
