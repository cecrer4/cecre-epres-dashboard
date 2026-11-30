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


def generar_resumen_txt(ruta_salida: str = "resumen_para_informe.txt") -> Path:
    df_raw = cargar_base_desde_data()
    if df_raw.empty:
        raise RuntimeError("No se encontró ninguna base cargada en la carpeta data/.")

    df_ipc = obtener_serie_ipc()
    df_proc, meta = procesar_base_epres(df_raw, df_ipc)

    resumen = resumen_indicadores(df_proc)
    df_tab = construir_tabulado(df_proc, "Edicion_Cat", observed=True)
    df_dist_solv = distribucion_niveles_por_edicion(df_proc, "Estrato_Solvencia")
    df_fuentes = fuentes_ingreso_ponderadas(df_proc)
    df_ajuste = estrategias_ajuste_ponderadas(df_proc)
    df_cls = resumen_por_clase_social(df_proc)
    df_gen = construir_tabulado(df_proc, "s1p2_GeneroEnc", observed=True)
    df_edad = construir_tabulado(df_proc, "EdadEncIntervalo", observed=True)
    df_ing_gen = serie_por_dimension_edicion(df_proc, "s1p2_GeneroEnc", "Ing_Ind_Real")
    df_ing_edad = serie_por_dimension_edicion(df_proc, "EdadEncIntervalo", "Ing_Fam_Real")

    bloques: list[str] = []
    bloques.append("=== RESUMEN EPRES - CECRE (PARA ACTUALIZACIÓN DE INFORME) ===")
    bloques.append(f"Escala Vulnerabilidad: 0-{ESCALA_VULNERABILIDAD} | Escala Solvencia: 0-{ESCALA_SOLVENCIA}")
    bloques.append(f"Metadatos procesamiento: {meta}")

    bloques.append("\n--- 1. INDICADORES CLAVE (RESUMEN GLOBAL Y ÚLTIMA EDICIÓN) ---")
    for k, v in resumen.items():
        bloques.append(f"{k}: {v}")

    bloques.append("\n--- 2. TRAYECTORIA POR EDICIÓN ---")
    bloques.append(df_tab.to_string(index=False))

    bloques.append("\n--- 3. DISTRIBUCIÓN POR ESTRATO DE SOLVENCIA (% PONDH) ---")
    bloques.append(df_dist_solv.to_string(index=False))

    bloques.append("\n--- 4. FUENTES DE INGRESO DEL HOGAR (% PONDH ACUMULADO) ---")
    bloques.append(df_fuentes.sort_values("Pct", ascending=False).to_string(index=False))

    bloques.append("\n--- 5. ESTRATEGIAS DE AJUSTE O AYUDA (% PONDH ACUMULADO) ---")
    bloques.append(df_ajuste.sort_values("Pct", ascending=False).to_string(index=False))

    bloques.append("\n--- 6. DESAGREGACIÓN POR GÉNERO (ACUMULADO) ---")
    bloques.append(df_gen.to_string(index=False))

    bloques.append("\n--- 7. INGRESO INDIVIDUAL REAL POR GÉNERO Y EDICIÓN ---")
    bloques.append(df_ing_gen.to_string(index=False))

    bloques.append("\n--- 8. DESAGREGACIÓN POR TRAMO ETARIO (ACUMULADO) ---")
    bloques.append(df_edad.to_string(index=False))

    bloques.append("\n--- 9. INGRESO FAMILIAR REAL POR TRAMO ETARIO Y EDICIÓN ---")
    bloques.append(df_ing_edad.to_string(index=False))

    bloques.append("\n--- 10. VALIDACIÓN POR CLASE SOCIAL AUTOPERCIBIDA ---")
    bloques.append(df_cls.to_string(index=False))

    salida = Path(ruta_salida)
    salida.write_text("\n".join(bloques), encoding="utf-8")
    return salida


if __name__ == "__main__":
    archivo = generar_resumen_txt()
    print(f"Resumen exportado correctamente en: {archivo.resolve()}")
