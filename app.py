from __future__ import annotations

import re
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.estilo import fmt_num, fmt_pct, inyectar_css, mostrar_tabla
from src.graficos import (
    grafico_apilado_estratos,
    grafico_barras_horizontales,
    grafico_evolucion_solvencia,
    grafico_evolucion_vulnerabilidad,
    grafico_ingreso_real,
    grafico_ingreso_real_media,
    grafico_multiserie_dimension,
    grafico_por_clase,
)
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
from src.informe.datos import construir_datos_informe, describir_filtros
from src.informe.narrativa import construir_narrativa
from src.informe.render import construir_html, html_a_pdf

st.set_page_config(
    page_title="Monitor Socioeconómico EPRES - CeCRE",
    page_icon="📊",
    layout="wide",
)

inyectar_css()


def _mostrar_grafico(fig, key: str, height: int = 390) -> None:
    st.plotly_chart(
        fig,
        height=height,
        width="stretch",
        key=key,
        config={
            "displaylogo": False,
            "responsive": True,
        },
    )


def _html_a_md(texto: str) -> str:
    """Convierte el HTML mínimo de la narrativa (<b>, <sub>) a Markdown."""
    texto = re.sub(r"</?b>", "**", texto)
    return re.sub(r"</?sub>", "", texto)


def _cajita_cecre(titulo: str, descripcion: str) -> None:
    with st.container(border=True):
        st.markdown(f"**{titulo}**\n\n{descripcion}")


def _calcular_ing_per_capita_actual(df_sub: pd.DataFrame, resumen_dict: dict) -> float | None:
    if df_sub is None or df_sub.empty:
        return None
    if "Ing_Fam_Per_Capita_Real" in df_sub.columns:
        serie_pc = pd.to_numeric(df_sub["Ing_Fam_Per_Capita_Real"], errors="coerce")
        pesos = pd.to_numeric(df_sub.get("PONDH", 1.0), errors="coerce").fillna(1.0)
        valid = serie_pc.notna() & pesos.notna() & (pesos > 0)
        if valid.any():
            ed_act = resumen_dict.get("ed_actual")
            if ed_act is not None and "Edicion_Cat" in df_sub.columns:
                mask_ed = valid & (df_sub["Edicion_Cat"].astype(str) == str(ed_act))
                if mask_ed.any():
                    return float(np.average(serie_pc[mask_ed], weights=pesos[mask_ed]))
            return float(np.average(serie_pc[valid], weights=pesos[valid]))
    return None


st.markdown(
    f"""
    <div class="banner-cecre">
        <h1>Monitor Socioeconómico EPRES — CeCRE</h1>
        <p>Exploración interactiva por indicadores: Vulnerabilidad económica (0–{ESCALA_VULNERABILIDAD}) y Solvencia del hogar (0–{ESCALA_SOLVENCIA})</p>
        <span class="chip">✦ Indicador 1: Vulnerabilidad (0–{ESCALA_VULNERABILIDAD})</span>
        <span class="chip">✦ Indicador 2: Solvencia (0–{ESCALA_SOLVENCIA})</span>
        <span class="chip">✦ Informe A4 en vivo</span>
    </div>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=3600, show_spinner=False)
def _cargar_y_procesar(
    sheet_name: str | None,
    indec_token: str | None,
    indec_region: str,
):
    df_raw = cargar_base_desde_data(sheet_name=sheet_name)
    if df_raw.empty:
        return df_raw, None, None
    df_ipc = obtener_serie_ipc(token=indec_token, region=indec_region)
    df_proc, meta = procesar_base_epres(df_raw, df_ipc, region_ipc=indec_region)
    return df_proc, df_ipc, meta


sheet_name = None
indec_token = None
indec_region = "Pampeana"
try:
    if "drive" in st.secrets:
        sheet_name = st.secrets["drive"].get("sheet_name")
    if "indec" in st.secrets:
        indec_token = st.secrets["indec"].get("token")
        indec_region = st.secrets["indec"].get("region", "Pampeana")
except Exception:
    pass

with st.spinner("Cargando base EPRES y serie IPC filtrada..."):
    df_proc, df_ipc, meta = _cargar_y_procesar(
        sheet_name=sheet_name,
        indec_token=indec_token,
        indec_region=indec_region,
    )

if df_proc is None or df_proc.empty:
    st.warning("No se encontró ninguna base cargada en la carpeta `data/`.")
    st.stop()

with st.sidebar:
    st.markdown("### Filtros")
    ediciones_disp = [str(e) for e in df_proc["Edicion_Cat"].cat.categories]
    ediciones_sel = st.multiselect("Ediciones", options=ediciones_disp, default=ediciones_disp)

    tramos_disp = sorted(df_proc["EdadEncIntervalo"].dropna().unique().astype(str).tolist())
    tramos_sel = st.multiselect("Tramo etario", options=tramos_disp, default=tramos_disp)

    generos_disp = sorted(df_proc["s1p2_GeneroEnc"].dropna().unique().astype(str).tolist())
    generos_sel = st.multiselect("Género", options=generos_disp, default=generos_disp)

df_filt = df_proc.copy()
if ediciones_sel:
    df_filt = df_filt[df_filt["Edicion_Cat"].astype(str).isin(ediciones_sel)]
if tramos_sel:
    df_filt = df_filt[df_filt["EdadEncIntervalo"].astype(str).isin(tramos_sel)]
if generos_sel:
    df_filt = df_filt[df_filt["s1p2_GeneroEnc"].astype(str).isin(generos_sel)]
filtros_sin_resultado = df_filt.empty
if filtros_sin_resultado:
    df_filt = df_proc.copy()

# Filtros elegidos, para que el informe diga a qué subconjunto se refiere
filtros_informe = None
if not filtros_sin_resultado:
    filtros_informe = describir_filtros(
        {
            "Ediciones": (ediciones_sel, ediciones_disp),
            "Tramo etario": (tramos_sel, tramos_disp),
            "Género": (generos_sel, generos_disp),
        },
        n_filtrado=len(df_filt),
        n_total=len(df_proc),
    )

df_tab = construir_tabulado(df_filt, "Edicion_Cat", observed=True)
df_dist = distribucion_niveles_por_edicion(df_filt, "Estrato_Solvencia")
df_fuentes = fuentes_ingreso_ponderadas(df_filt)
df_ajuste = estrategias_ajuste_ponderadas(df_filt)
df_ing_gen = serie_por_dimension_edicion(df_filt, "s1p2_GeneroEnc", "Ing_Ind_Real", estadistico="mediana")
df_ing_gen_media = serie_por_dimension_edicion(df_filt, "s1p2_GeneroEnc", "Ing_Ind_Real", estadistico="media")
df_ing_edad = serie_por_dimension_edicion(df_filt, "EdadEncIntervalo", "Ing_Fam_Real", estadistico="mediana")
df_ing_edad_media = serie_por_dimension_edicion(df_filt, "EdadEncIntervalo", "Ing_Fam_Real", estadistico="media")
df_cls = resumen_por_clase_social(df_filt)
df_gen_tab = construir_tabulado(df_filt, "s1p2_GeneroEnc", observed=True)
df_edad_tab = construir_tabulado(df_filt, "EdadEncIntervalo", observed=True)
resumen = resumen_indicadores(df_filt)
ing_pc_prom = _calcular_ing_per_capita_actual(df_filt, resumen)

tab_ind1, tab_ind2, tab_inf = st.tabs(
    [
        f"1 · Vulnerabilidad económica (0–{ESCALA_VULNERABILIDAD})",
        f"2 · Solvencia del hogar (0–{ESCALA_SOLVENCIA})",
        "3 · Informe y descarga PDF",
    ]
)

with tab_ind1:
    st.subheader(f"Vulnerabilidad económica del hogar · Escala 0–{ESCALA_VULNERABILIDAD}")

    with st.container(border=True):
        st.markdown(
            "¿Qué mide este indicador? Resume la exposición de los hogares a tensiones económicas cotidianas a partir de tres componentes: "
            "(1) **Ahorro** (0–1 pt: 1 punto si no les alcanza y tienen dificultades), "
            "(2) **Hambre** (0 o 2 pts: 2 puntos ante respuesta afirmativa en cuanto a falta de alimento) y "
            "(3) **Ayuda económica** (0–5 pts: 1 punto por cada ayuda afirmativa en planes sociales o allegados)."
        )
        v1_c, v2_c, v3_c, v4_c = st.columns(4)
        with v1_c:
            _cajita_cecre(
                "Sin vulnerabilidad: 0 pts",
                "Hogares sin privación alimentaria, sin ayuda económica ni dificultad marcada de ahorro.",
            )
        with v2_c:
            _cajita_cecre(
                "Vulnerabilidad baja: 1 a 2 pts",
                "Hogares con tensiones puntuales o señales leves de fragilidad económica.",
            )
        with v3_c:
            _cajita_cecre(
                "Vulnerabilidad intermedia: 3 a 5 pts",
                "Hogares con acumulación moderada de carencias o mayor recurrencia a ayuda.",
            )
        with v4_c:
            _cajita_cecre(
                f"Vulnerabilidad alta: 6 a {ESCALA_VULNERABILIDAD} pts",
                "Hogares con mayor acumulación de privación alimentaria, ayuda o dificultad económica.",
            )

    v1, v2, v3, v4, v5 = st.columns(5)
    with v1:
        st.metric("Vulnerabilidad media actual", fmt_num(resumen["vuln_actual"], dec=2), help=f"Escala de 0 a {ESCALA_VULNERABILIDAD} puntos.")
    with v2:
        st.metric("Sin vulnerabilidad", fmt_pct(resumen["sin_vuln_actual"], dec=1), help="Hogares con 0 puntos.")
    with v3:
        st.metric("Ing. familiar mediano real", fmt_num(resumen["ing_fam_actual"], dec=0, prefix="$"))
    with v4:
        st.metric("Ing. familiar medio real", fmt_num(resumen["ing_fam_media_actual"], dec=0, prefix="$"))
    with v5:
        st.metric(
            "Ing. del hogar per cápita promedio",
            fmt_num(ing_pc_prom, dec=0, prefix="$") if ing_pc_prom is not None else "N/D",
        )

    gv1, gv2 = st.columns(2)
    with gv1:
        _mostrar_grafico(grafico_evolucion_vulnerabilidad(df_tab), key="t1_ev_vuln", height=390)
    with gv2:
        _mostrar_grafico(grafico_ingreso_real(df_tab), key="t1_ing_real", height=390)

    gv2b, gv2c = st.columns(2)
    with gv2b:
        _mostrar_grafico(grafico_ingreso_real_media(df_tab), key="t1_ing_media", height=390)
    with gv2c:
        _mostrar_grafico(
            grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
            key="t1_ing_gen_media",
            height=390,
        )

    gv3, gv4 = st.columns(2)
    with gv3:
        _mostrar_grafico(
            grafico_barras_horizontales(
                df_fuentes,
                "Principales Fuentes de Ingreso del Hogar (%)",
                PALETA["azul"],
            ),
            key="t1_fuentes",
            height=390,
        )
    with gv4:
        _mostrar_grafico(
            grafico_barras_horizontales(
                df_ajuste,
                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                PALETA["turquesa"],
            ),
            key="t1_ajuste",
            height=390,
        )

    gv5, gv6 = st.columns(2)
    with gv5:
        _mostrar_grafico(
            grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
            key="t1_ing_gen",
            height=390,
        )
    with gv6:
        _mostrar_grafico(
            grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
            key="t1_ing_edad",
            height=390,
        )

    st.markdown("#### Cuadro por edición — Vulnerabilidad, medias y medianas reales")
    mostrar_tabla(
        df_tab[
            [
                "Edicion_Cat",
                "Casos_N",
                "Vuln_Eco_Pond",
                "Sin_Vuln_Pct",
                "Vuln_Baja_Pct",
                "Vuln_Media_Pct",
                "Vuln_Alta_Pct",
                "Ing_Fam_Med_Pond",
                "Ing_Fam_Media_Pond",
                "Ing_Ind_Med_Pond",
                "Ing_Ind_Media_Pond",
            ]
        ],
        dec=2,
    )

with tab_ind2:
    st.subheader(f"Solvencia del hogar · Escala 0–{ESCALA_SOLVENCIA}")

    with st.container(border=True):
        st.markdown(
            "¿Qué mide este indicador? Evalúa el respaldo material y financiero del hogar a partir de 4 bloques: "
            "(1) **Equipamiento y conectividad** (0–8 pts: 1 punto por cada ítem válido de equipamiento y conectividad en el hogar, "
            "excluyendo moto eléctrica, auto eléctrico y monopatín eléctrico), "
            "(2) **Movilidad** (0 si no tiene auto, 1 si tiene 1 auto, 2 si tiene 2 autos, 3 si tiene 3 autos o más), "
            "(3) **Servicio doméstico** (0 si no tiene servicio doméstico y 1 si tiene) y "
            "(4) **Ausencia de ajuste financiero negativo** (0–3 pts: 1 punto por cada respuesta *No* en descapitalización, refinanciamiento y endeudamiento)."
        )
        s_b, s_m, s_a = st.columns(3)
        with s_b:
            _cajita_cecre(
                "Solvencia baja: 0 a 5 pts",
                "Menor equipamiento o respaldo relativo y mayor recurrencia a ajustes financieros.",
            )
        with s_m:
            _cajita_cecre(
                "Solvencia media: 6 a 10 pts",
                "Nivel intermedio de equipamiento, conectividad o estabilidad financiera del hogar.",
            )
        with s_a:
            _cajita_cecre(
                f"Solvencia alta: 11 a {ESCALA_SOLVENCIA} pts",
                "Mayor dotación de bienes y servicios y menor recurrencia a ajustes financieros.",
            )

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric("Solvencia media actual", fmt_num(resumen["solv_actual"], dec=2), help=f"Escala de 0 a {ESCALA_SOLVENCIA} puntos.")
    with s2:
        st.metric("Solvencia media + alta", fmt_pct(resumen["pct_media_alta"], dec=1))
    with s3:
        st.metric("Solvencia alta", fmt_pct(resumen["pct_alta"], dec=1))
    with s4:
        st.metric("Media solvencia serie", fmt_num(resumen["solv_media_global"], dec=2))

    gs1, gs2 = st.columns(2)
    with gs1:
        _mostrar_grafico(grafico_evolucion_solvencia(df_tab), key="t2_ev_solv", height=390)
    with gs2:
        _mostrar_grafico(grafico_apilado_estratos(df_dist), key="t2_estratos", height=390)

    gs3, gs4 = st.columns(2)
    with gs3:
        _mostrar_grafico(
            grafico_por_clase(
                df_cls,
                "Vuln_Eco_Pond",
                f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                PALETA["azul"],
                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
            ),
            key="t2_cls_vuln",
            height=390,
        )
    with gs4:
        _mostrar_grafico(
            grafico_por_clase(
                df_cls,
                "Solvencia_Pond",
                f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                PALETA["esmeralda"],
                y_max=max(float(ESCALA_SOLVENCIA), float(df_cls["Solvencia_Pond"].max() * 1.2)) if not df_cls.empty else float(ESCALA_SOLVENCIA),
            ),
            key="t2_cls_solv",
            height=390,
        )

    gs5, gs6 = st.columns(2)
    with gs5:
        _mostrar_grafico(
            grafico_por_clase(
                df_cls,
                "Ing_Fam_Media_Pond",
                "Ingreso Familiar Medio Real por Clase Autopercibida ($)",
                PALETA["turquesa"],
                y_max=max(1.0, float(df_cls["Ing_Fam_Media_Pond"].max() * 1.2)) if not df_cls.empty else 1.0,
            ),
            key="t2_cls_ing_media",
            height=390,
        )
    with gs6:
        _mostrar_grafico(
            grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
            key="t2_ing_edad_media",
            height=390,
        )

    st.markdown("#### Distribución por estrato de solvencia (%)")
    mostrar_tabla(df_dist, dec=1)

    st.markdown("#### Resumen por clase social autopercibida (medias y medianas)")
    mostrar_tabla(df_cls, dec=2)

with tab_inf:
    st.subheader("Informe técnico automático — EPRES (CeCRE)")
    st.caption(
        "El texto del informe se redacta automáticamente con reglas fijas a partir de los datos, "
        "con la misma estética y los mismos gráficos que este monitor."
    )

    # 1) Último informe oficial generado por GitHub Actions (base completa, sin filtros)
    ruta_ultimo = Path("informes") / "Informe_EPRES_ultimo.pdf"
    col_a, col_b = st.columns(2)
    with col_a:
        with st.container(border=True):
            st.markdown("**Informe oficial (base completa)**")
            if ruta_ultimo.exists():
                st.caption("Se genera solo cada vez que se sube una base nueva a `data/`.")
                st.download_button(
                    "⬇ Descargar último informe (PDF A4)",
                    data=ruta_ultimo.read_bytes(),
                    file_name=f"Informe_EPRES_{resumen['ed_actual']}.pdf",
                    mime="application/pdf",
                    key="dl_informe_oficial",
                )
            else:
                st.info("Todavía no hay un informe generado en la carpeta `informes/` del repositorio.")

    # 2) Informe a medida con los filtros elegidos en la barra lateral
    with col_b:
        with st.container(border=True):
            st.markdown("**Informe con los filtros actuales**")
            st.caption("Usa las ediciones, tramos etarios y géneros seleccionados en la barra lateral.")
            if filtros_sin_resultado:
                st.warning("Los filtros elegidos no dejan casos: el informe se generaría con la base completa.")
            elif filtros_informe and filtros_informe["hay_filtro"]:
                st.markdown(
                    "**Filtros aplicados:** "
                    + " · ".join(f"{f['dimension']}: {f['texto']}" for f in filtros_informe["detalle"])
                    + f" · **n = {filtros_informe['n_txt']}** de {filtros_informe['n_total_txt']} casos"
                )
            else:
                st.caption("No hay filtros activos: el informe usa la base completa.")
            if st.button("Generar informe filtrado", key="btn_informe_filtrado"):
                with st.spinner("Redactando el informe y dibujando los gráficos..."):
                    html_inf = construir_html(df_filt, meta, filtros=filtros_informe)
                    try:
                        with tempfile.TemporaryDirectory() as tmp_dir:
                            pdf_path = html_a_pdf(html_inf, Path(tmp_dir) / "informe.pdf")
                            st.session_state["informe_pdf"] = pdf_path.read_bytes()
                        st.session_state.pop("informe_html", None)
                    except Exception:
                        # Sin Chrome en el servidor: se entrega el HTML, que se imprime a PDF desde el navegador.
                        st.session_state["informe_html"] = html_inf.encode("utf-8")
                        st.session_state.pop("informe_pdf", None)
            if "informe_pdf" in st.session_state:
                st.download_button(
                    "⬇ Descargar informe filtrado (PDF A4)",
                    data=st.session_state["informe_pdf"],
                    file_name="Informe_EPRES_filtrado.pdf",
                    mime="application/pdf",
                    key="dl_informe_pdf",
                )
            elif "informe_html" in st.session_state:
                st.download_button(
                    "⬇ Descargar informe filtrado (HTML para imprimir)",
                    data=st.session_state["informe_html"],
                    file_name="Informe_EPRES_filtrado.html",
                    mime="text/html",
                    key="dl_informe_html",
                )
                st.caption("Abrilo en el navegador y usá Imprimir → Guardar como PDF (tamaño A4, con gráficos de fondo).")

    # 3) Vista previa del texto, que se actualiza con los filtros
    st.markdown("#### Vista previa del texto del informe")
    try:
        datos_inf = construir_datos_informe(df_filt, meta, filtros=filtros_informe)
        for sec in construir_narrativa(datos_inf):
            with st.expander(sec["titulo"], expanded=sec["titulo"] == "Síntesis ejecutiva"):
                for p in sec.get("parrafos", []):
                    st.markdown(_html_a_md(p))
                for h in sec.get("hallazgos", []):
                    st.markdown("- " + _html_a_md(h))
    except Exception as exc:
        st.warning(f"No se pudo redactar la vista previa con esta selección: {exc}")
