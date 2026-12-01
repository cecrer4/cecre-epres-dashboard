import pandas as pd
from src.api_indec import obtener_diccionario_ipc


def resolver_ipc_base(
    ipc_por_periodo: dict[str, float],
    periodo_objetivo: str | None = "202610",
) -> tuple[str, float]:
    """
    Devuelve (periodo_base_efectivo, ipc_base).
    Si periodo_objetivo no está publicado aún en la serie de índices válidos,
    toma el último período disponible en la API.
    """
    if not ipc_por_periodo:
        raise ValueError("El diccionario de IPC está vacío.")

    periodos_ordenados = sorted(ipc_por_periodo.keys())

    if periodo_objetivo and str(periodo_objetivo) in ipc_por_periodo:
        p = str(periodo_objetivo)
        return p, float(ipc_por_periodo[p])

    ultimo_periodo = periodos_ordenados[-1]
    return ultimo_periodo, float(ipc_por_periodo[ultimo_periodo])


def deflactar_ingresos(
    df: pd.DataFrame,
    col_monto_nominal: str,
    col_periodo: str,
    col_monto_real: str = "ingreso_real",
    periodo_base: str | None = "202610",
    region_ipc: str = "Pampeana",
    ipc_por_periodo: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, dict]:
    """
    Deflacta una columna de ingresos nominales a pesos constantes del periodo_base
    usando el Nivel General (tipo_de_indicador='Indice') de la API del INDEC.
    Retorna (df_resultado, meta_ipc).
    """
    if ipc_por_periodo is None:
        ipc_por_periodo = obtener_diccionario_ipc(region=region_ipc)

    periodo_efectivo, ipc_base = resolver_ipc_base(
        ipc_por_periodo=ipc_por_periodo,
        periodo_objetivo=periodo_base,
    )

    out = df.copy()
    periodos_serie = out[col_periodo].astype(str).str.strip()
    out["_ipc_edicion"] = periodos_serie.map(ipc_por_periodo)

    periodos_faltantes = sorted(
        periodos_serie[out["_ipc_edicion"].isna()].unique().tolist()
    )
    if periodos_faltantes:
        raise KeyError(
            f"Faltan índices IPC ({region_ipc}) para los períodos: {periodos_faltantes}"
        )

    out[col_monto_real] = (
        pd.to_numeric(out[col_monto_nominal], errors="coerce")
        * (ipc_base / out["_ipc_edicion"])
    )

    anio = int(periodo_efectivo[:4])
    mes = int(periodo_efectivo[4:6])
    meses_es = {
        1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
        5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
        9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
    }

    meta_ipc = {
        "region_ipc": region_ipc,
        "periodo_solicitado": periodo_base,
        "base_monetaria": f"{meses_es.get(mes, mes)} {anio} ({periodo_efectivo})",
        "periodo_base": periodo_efectivo,
        "ipc_base": round(ipc_base, 4),
    }
    return out, meta_ipc
