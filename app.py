from __future__ import annotations

import streamlit as st

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD
from src.estilo import fmt_num, fmt_pct, inyectar_css, mostrar, mostrar_tabla
from src.graficos import (
    grafico_apilado_estratos,
    grafico_evolucion_solvencia,
    grafico_ingreso_real,
)
from src.metricas_eda import (
    construir_tabulado,
    distribucion_niveles_por_edicion,
    resumen_solvencia_informe,
)
from src.procesamiento import procesar_base_epres
from src.reporte_pdf import construir_parrafo_solvencia, generar_pdf_a4

st.set_page_config(
    page_title="Monitor Socioeconómico EPRES - CeCRE",
    page_icon="📊",
    layout="wide",
)

inyectar_css()

st.markdown(
    f"""
    <div class="banner-cecre">
        <h1>Monitor Socioeconómico EPRES — CeCRE</h1>
        <p>Seguimiento de ingresos reales, vulnerabilidad económica y solvencia del hogar (escala 0–{ESCALA_SOLVENCIA})</p>
        <span class="chip">Escala Solvencia: 0–{ESCALA_SOLVENCIA}</span>
        <span class="chip">Escala Vulnerabilidad: 0–{ESCALA_VULNERABILIDAD}</span>
        <span class="chip">Formato es-AR</span>
    </div>
    """,
    unsafe_allow_html=True,
)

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

df_raw = cargar_base_desde_data(sheet_name=sheet_name)

if df_raw.empty:
    st.warning("No se encontró ninguna base cargada en la carpeta `data/`.")
    st.stop()

df_ipc = obtener_serie_ipc(token=indec_token, region=indec_region)
df_proc, meta = procesar_base_epres(df_raw, df_ipc)

with st.sidebar:
    st.markdown("### Filtros")
    ediciones_disp = [str(e) for e in df_proc["Edicion_Cat"].cat.categories]
    ediciones_sel = st.multiselect("Ediciones", options=ediciones_disp, default=ediciones_disp)

df_filt = df_proc[df_proc["Edicion_Cat"].astype(str).isin(ediciones_sel)].copy() if ediciones_sel else df_proc.copy()
if df_filt.empty:
    df_filt = df_proc.copy()

df_tab = construir_tabulado(df_filt, "Edicion_Cat", observed=True)
df_dist = distribucion_niveles_por_edicion(df_filt, "Estrato_Solvencia")
resumen = resumen_solvencia_informe(df_filt)

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.metric(f"Solvencia actual (0–{ESCALA_SOLVENCIA})", fmt_num(resumen["solv_actual"], dec=2))
with c2:
    st.metric("Solvencia media + alta", fmt_pct(resumen["pct_media_alta"], dec=1))
with c3:
    med_ing = df_tab["Ing_Fam_Med_Pond"].iloc[-1] if not df_tab.empty else 0.0
    st.metric("Ingreso familiar mediano real", fmt_num(med_ing, dec=0, prefix="$"))
with c4:
    st.metric("Registros analizados", fmt_num(len(df_filt), dec=0))

st.markdown("---")

tab_graf, tab_tablas, tab_informe = st.tabs(["Gráficos", "Tabulados", "Informe y descarga A4"])

with tab_graf:
    mostrar(grafico_evolucion_solvencia(df_tab), height=430)
    col_g1, col_g2 = st.columns(2)
    with col_g1:
        mostrar(grafico_apilado_estratos(df_dist), height=420)
    with col_g2:
        mostrar(grafico_ingreso_real(df_tab), height=420)

with tab_tablas:
    st.subheader("Cuadro resumen por edición")
    mostrar_tabla(df_tab, dec=2)
    st.subheader("Distribución por estrato de solvencia (%)")
    mostrar_tabla(df_dist, dec=1)

with tab_informe:
    st.subheader("Vista previa del informe")
    pdf_bytes = generar_pdf_a4(resumen, df_tab)
    st.download_button(
        label="Descargar informe en PDF (A4)",
        data=pdf_bytes,
        file_name="Informe_EPRES_CeCRE_A4.pdf",
        mime="application/pdf",
    )

    st.markdown('<div class="informe-preview">', unsafe_allow_html=True)
    st.markdown("### Recomposición de la solvencia del hogar")
    st.write(construir_parrafo_solvencia(resumen))
    st.markdown("### Cuadro sintetizado")
    mostrar_tabla(df_tab, dec=2)
    st.markdown("</div>", unsafe_allow_html=True)
