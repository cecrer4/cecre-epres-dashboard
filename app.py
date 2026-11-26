import base64
import streamlit as st

from src.api_indec import obtener_serie_ipc
from src.config import ORDEN_EDICIONES, PALETA_CECRE
from src.drive_connector import (
    cargar_excel_desde_carpeta_drive,
    cargar_ultimo_pdf_desde_carpeta_drive,
)
from src.graficos import (
    grafico_apilado_niveles,
    grafico_barras_horizontales,
    grafico_barras_indicador,
    grafico_clase_social,
    grafico_evolucion_multiserie,
    grafico_linea_ingresos,
)
from src.metricas_eda import (
    auditar_no_respuesta,
    calcular_fuentes_y_ajuste,
    construir_tabulado,
    distribucion_niveles_por_edicion,
)
from src.procesamiento import procesar_base_epres

st.set_page_config(
    page_title="Monitor Socioeconómico EPRES — CeCRE",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600;700&display=swap');
    html, body, [class*="css"] {{
        font-family: 'Noto Sans', sans-serif;
    }}
    .banner-cecre {{
        background: linear-gradient(90deg, {PALETA_CECRE["azul"]} 0%, {PALETA_CECRE["turquesa"]} 100%);
        padding: 1.25rem 1.6rem;
        border-radius: 10px;
        color: white;
        margin-bottom: 1.2rem;
    }}
    .banner-cecre h1 {{
        margin: 0;
        font-size: 1.55rem;
        font-weight: 700;
        color: white;
    }}
    .banner-cecre p {{
        margin: 0.25rem 0 0 0;
        font-size: 0.92rem;
        opacity: 0.92;
    }}
    div[data-testid="stMetric"] {{
        background-color: {PALETA_CECRE["fondo_card"]};
        border-left: 4px solid {PALETA_CECRE["turquesa"]};
        padding: 0.85rem 1rem;
        border-radius: 8px;
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=3600)
def obtener_datos_procesados():
    df_raw, nombre_excel = cargar_excel_desde_carpeta_drive()
    df_ipc = obtener_serie_ipc()
    df_proc, meta = procesar_base_epres(df_raw, df_ipc)
    meta["archivo_excel"] = nombre_excel
    return df_proc, meta


df_full, meta = obtener_datos_procesados()

with st.sidebar:
    st.markdown("### Centro Coordinador Regional de Estadística")
    st.caption("Consejo Económico y Social de Río Cuarto")
    st.divider()

    if st.button("Actualizar datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    ediciones_disp = [e for e in ORDEN_EDICIONES if e in df_full["Edicion"].unique()]
    sel_ediciones = st.multiselect("Ediciones EPRES", options=ediciones_disp, default=ediciones_disp)

    generos_disp = sorted(df_full["s1p2_GeneroEnc"].dropna().unique().tolist())
    sel_generos = st.multiselect("Género", options=generos_disp, default=generos_disp)

    tramos_disp = ["15–29", "30–44", "45–59", "60+"]
    sel_tramos = st.multiselect("Tramo etario", options=tramos_disp, default=tramos_disp)

    st.divider()
    st.caption(f"Archivo origen: **{meta['archivo_excel']}**")
    st.caption(f"Base monetaria: **{meta['periodo_base_txt']}**")
    st.caption(f"Registros totales: **{meta['n_total']:,}**")

df = df_full[
    df_full["Edicion"].isin(sel_ediciones)
    & df_full["s1p2_GeneroEnc"].isin(sel_generos)
    & df_full["Tramo_Etario"].astype(str).isin(sel_tramos)
].copy()

if df.empty:
    st.warning("No hay registros que coincidan con los filtros seleccionados en la barra lateral.")
    st.stop()

st.markdown(
    f"""
    <div class="banner-cecre">
        <h1>Monitor Socioeconómico EPRES — Ingresos, Vulnerabilidad y Solvencia</h1>
        <p>Encuesta de Percepción y Realidad Económica y Social · Precios constantes de {meta['periodo_base_txt']} (IPC Pampeana — INDEC)</p>
    </div>
    """,
    unsafe_allow_html=True,
)

df_ed = construir_tabulado(df, "Edicion_Cat", observed=True)
ultima = df_ed.iloc[-1]
anterior = df_ed.iloc[-2] if len(df_ed) >= 2 else None

c1, c2, c3, c4 = st.columns(4)
with c1:
    delta_fam = f"{((ultima['Ing_Fam_Med_Pond'] / anterior['Ing_Fam_Med_Pond']) - 1) * 100:+.1f}% vs {anterior['Edicion_Cat']}" if anterior is not None else None
    st.metric(f"Ingreso Familiar Mediano ({ultima['Edicion_Cat']})", f"${ultima['Ing_Fam_Med_Pond']:,.0f}", delta=delta_fam)
with c2:
    delta_ind = f"{((ultima['Ing_Ind_Med_Pond'] / anterior['Ing_Ind_Med_Pond']) - 1) * 100:+.1f}% vs {anterior['Edicion_Cat']}" if anterior is not None else None
    st.metric(f"Ingreso Individual Mediano ({ultima['Edicion_Cat']})", f"${ultima['Ing_Ind_Med_Pond']:,.0f}", delta=delta_ind)
with c3:
    delta_vuln = f"{ultima['Vuln_Eco_Pond'] - anterior['Vuln_Eco_Pond']:+.2f} pts" if anterior is not None else None
    st.metric(f"Vulnerabilidad Económica ({ultima['Edicion_Cat']})", f"{ultima['Vuln_Eco_Pond']:.2f} / 8", delta=delta_vuln, delta_color="inverse")
with c4:
    delta_solv = f"{ultima['Solvencia_Pond'] - anterior['Solvencia_Pond']:+.2f} pts" if anterior is not None else None
    st.metric(f"Solvencia del Hogar ({ultima['Edicion_Cat']})", f"{ultima['Solvencia_Pond']:.2f} / 13", delta=delta_solv)

st.markdown("")

tab_ing, tab_vuln, tab_solv, tab_eda, tab_pdf = st.tabs([
    "1. Ingresos Reales",
    "2. Vulnerabilidad Económica (0–8)",
    "3. Solvencia del Hogar (0–13)",
    "4. Estructura de Ingresos y Ajuste (EDA)",
    "5. Informe Técnico (Último PDF)",
])

with tab_ing:
    st.plotly_chart(grafico_linea_ingresos(df_ed, meta["periodo_base_txt"]), use_container_width=True)
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        df_gen = construir_tabulado(df, "s1p2_GeneroEnc", observed=True)
        st.subheader("Brecha por género (ponderado)")
        st.dataframe(df_gen.round(2), use_container_width=True, hide_index=True)
    with col_g2:
        df_edad = construir_tabulado(df, "Tramo_Etario", observed=True)
        st.subheader("Ingresos por tramo etario (ponderado)")
        st.dataframe(df_edad.round(2), use_container_width=True, hide_index=True)
    st.subheader("Serie histórica consolidada por edición")
    st.dataframe(df_ed.round(2), use_container_width=True, hide_index=True)

with tab_vuln:
    with st.expander("Metodología del Índice de Vulnerabilidad Económica (escala 0–8)"):
        st.markdown(
            """
            * **Insuficiencia de ingresos (`0–1`):** `1` si el ingreso del hogar no alcanza para cubrir gastos (`s4p4_CapacidadAhorro`), `0` si alcanza.
            * **Privación alimentaria (`0` o `2`):** `2` puntos ante respuesta afirmativa en `s4p5_Hambre`.
            * **Asistencia estatal y ayuda externa (`0–5`):** `1` punto por cada respuesta afirmativa en planes nacionales, provinciales, municipales, otros planes o ayuda de allegados (`s4p2_*`).
            * **Tramos:** Sin vulnerabilidad (`0`), Moderada (`1–2`), Alta (`3–8`). Pondera con `PONDH`.
            """
        )
    c_v1, c_v2 = st.columns(2)
    with c_v1:
        st.plotly_chart(
            grafico_barras_indicador(df_ed, "Vuln_Eco_Pond", "Vulnerabilidad Económica Media por Edición (0–8)", PALETA_CECRE["turquesa"], 1.0),
            use_container_width=True,
        )
    with c_v2:
        df_dist_v = distribucion_niveles_por_edicion(df, "Nivel_Vulnerabilidad")
        st.plotly_chart(
            grafico_apilado_niveles(
                df_dist_v,
                ["Sin vulnerabilidad (0)", "Vulnerabilidad moderada (1–2)", "Vulnerabilidad alta (3–8)"],
                [PALETA_CECRE["esmeralda"], PALETA_CECRE["acero"], PALETA_CECRE["azul"]],
                "Composición de Hogares según Nivel de Vulnerabilidad (% PONDH)",
            ),
            use_container_width=True,
        )
    df_clase = construir_tabulado(df[df["s4p8_Clase"].isin(["Alta", "Media Alta", "Media", "Media Baja", "Baja"])], "s4p8_Clase", observed=True)
    st.plotly_chart(
        grafico_clase_social(df_clase, "Vuln_Eco_Pond", "Vulnerabilidad Económica según Clase Social Autopercibida", PALETA_CECRE["azul"], 2.3),
        use_container_width=True,
    )

with tab_solv:
    with st.expander("Metodología del Índice de Solvencia del Hogar (escala 0–13)"):
        st.markdown(
            """
            * **Equipamiento y conectividad (`0–8`):** `1` punto por tenencia de TV, lavarropas, lavavajillas, microondas, aire acondicionado, freezer, alarma e internet (`s4p10_*`).
            * **Movilidad y servicio doméstico (`0–2`):** `1` punto por tenencia de auto (`s4p11_Auto`) y `1` punto por contratación de personal doméstico (`s4p13_personalDomestico`).
            * **Ausencia de ajuste financiero (`0–3`):** `1` punto por cada respuesta **negativa (`No`)** en descapitalización, refinanciamiento y endeudamiento (`s4p3_*`).
            * **Tramos:** Baja (`0–5`), Media (`6–8`), Alta (`9–13`). Pondera con `PONDH`.
            """
        )
    c_s1, c_s2 = st.columns(2)
    with c_s1:
        st.plotly_chart(
            grafico_barras_indicador(df_ed, "Solvencia_Pond", "Solvencia del Hogar Media por Edición (0–13)", PALETA_CECRE["esmeralda"], 13.5),
            use_container_width=True,
        )
    with c_s2:
        df_dist_s = distribucion_niveles_por_edicion(df, "Nivel_Solvencia")
        st.plotly_chart(
            grafico_apilado_niveles(
                df_dist_s,
                ["Solvencia baja (0–5)", "Solvencia media (6–8)", "Solvencia alta (9–13)"],
                [PALETA_CECRE["acero"], PALETA_CECRE["turquesa"], PALETA_CECRE["verde"]],
                "Composición de Hogares según Nivel de Solvencia (% PONDH)",
            ),
            use_container_width=True,
        )
    df_clase = construir_tabulado(df[df["s4p8_Clase"].isin(["Alta", "Media Alta", "Media", "Media Baja", "Baja"])], "s4p8_Clase", observed=True)
    st.plotly_chart(
        grafico_clase_social(df_clase, "Solvencia_Pond", "Solvencia del Hogar según Clase Social Autopercibida", PALETA_CECRE["esmeralda"], 13.5),
        use_container_width=True,
    )

with tab_eda:
    ed_opcion = st.selectbox("Seleccionar edición para el corte transversal:", options=["Todas"] + sel_ediciones)
    df_f, df_a, df_f_evol, df_a_evol = calcular_fuentes_y_ajuste(df, ed_opcion)
    c_e1, c_e2 = st.columns(2)
    with c_e1:
        st.plotly_chart(
            grafico_barras_horizontales(df_f, "Porcentaje", "Fuente", f"Fuentes de Ingreso del Hogar ({ed_opcion})", PALETA_CECRE["azul"]),
            use_container_width=True,
        )
    with c_e2:
        st.plotly_chart(
            grafico_barras_horizontales(df_a, "Porcentaje", "Estrategia", f"Estrategias de Ajuste y Ayuda ({ed_opcion})", PALETA_CECRE["turquesa"]),
            use_container_width=True,
        )
    c_ev1, c_ev2 = st.columns(2)
    with c_ev1:
        st.plotly_chart(
            grafico_evolucion_multiserie(
                df_f_evol,
                ["Sueldos / salarios", "Jubilación / pensión", "Ganancias / cuenta propia", "AUH / asignaciones", "Intereses / rentas fin."],
                "Evolución de Fuentes de Ingreso por Edición (% PONDH)",
                "% de hogares",
            ),
            use_container_width=True,
        )
    with c_ev2:
        st.plotly_chart(
            grafico_evolucion_multiserie(
                df_a_evol,
                ["Refinanciamiento de deudas", "Descapitalización (venta/ahorros)", "Endeudamiento", "Plan social nacional"],
                "Evolución de Estrategias de Ajuste por Edición (% PONDH)",
                "% de hogares",
            ),
            use_container_width=True,
        )
    with st.expander("Auditoría de calidad de datos y tasa de 'Nc' por variable"):
        st.dataframe(auditar_no_respuesta(df), use_container_width=True, hide_index=True)

with tab_pdf:
    pdf_bytes, nombre_pdf = cargar_ultimo_pdf_desde_carpeta_drive()
    if pdf_bytes:
        col_info, col_dl = st.columns([3, 1])
        with col_info:
            st.subheader("Informe Técnico y Análisis Socioeconómico — EPRES")
            st.caption(f"Archivo cargado desde data/: **{nombre_pdf}**")
        with col_dl:
            st.download_button(
                label="Descargar Informe PDF",
                data=pdf_bytes,
                file_name=nombre_pdf or "Informe_EPRES_CeCRE.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        base64_pdf = base64.b64encode(pdf_bytes).decode("utf-8")
        pdf_display = f'<iframe src="data:application/pdf;base64,{base64_pdf}" width="100%" height="820" type="application/pdf" style="border: 1px solid #CBD5E1; border-radius: 8px;"></iframe>'
        st.markdown(pdf_display, unsafe_allow_html=True)
    else:
        st.info("Subí el último informe en formato `.pdf` dentro de la carpeta `data/` del repositorio en GitHub.")
