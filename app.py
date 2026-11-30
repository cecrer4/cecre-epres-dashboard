from __future__ import annotations

import streamlit as st

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD
from src.estilo import fmt_num, fmt_pct, inyectar_css, mostrar, mostrar_tabla
from src.graficos import (
    grafico_apilado_estratos,
    grafico_evolucion_solvencia,
    grafico_evolucion_vulnerabilidad,
    grafico_ingreso_real,
)
from src.metricas_eda import (
    construir_tabulado,
    distribucion_niveles_por_edicion,
    resumen_indicadores,
)
from src.procesamiento import procesar_base_epres
from src.reporte_pdf import (
    construir_parrafo_solvencia,
    construir_parrafo_vulnerabilidad,
    generar_pdf_a4,
)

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
        <p>Exploración interactiva por indicadores: Vulnerabilidad económica (0–{ESCALA_VULNERABILIDAD}) y Solvencia del hogar (0–{ESCALA_SOLVENCIA})</p>
        <span class="chip">✦ Indicador 1: Vulnerabilidad (0–{ESCALA_VULNERABILIDAD})</span>
        <span class="chip">✦ Indicador 2: Solvencia (0–{ESCALA_SOLVENCIA})</span>
        <span class="chip">✦ Informe A4 en vivo</span>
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
if df_filt.empty:
    df_filt = df_proc.copy()

df_tab = construir_tabulado(df_filt, "Edicion_Cat", observed=True)
df_dist = distribucion_niveles_por_edicion(df_filt, "Estrato_Solvencia")
resumen = resumen_indicadores(df_filt)

tab_ind1, tab_ind2, tab_inf = st.tabs(
    [
        f"1 · Vulnerabilidad económica (0–{ESCALA_VULNERABILABILIDAD})",
        f"2 · Solvencia del hogar (0–{ESCALA_SOLVENCIA})",
        "3 · Informe y descarga PDF",
    ]
)

# --- PESTAÑA 1: INDICADOR 1 (VULNERABILIDAD ECONÓMICA 0–8) ---
with tab_ind1:
    st.subheader(f"Vulnerabilidad económica del hogar · Escala 0–{ESCALA_VULNERABILIDAD}")
    v1, v2, v3 = st.columns(3)
    with v1:
        st.metric(f"Vulnerabilidad actual (0–{ESCALA_VULNERABILIDAD})", fmt_num(resumen["vuln_actual"], dec=2))
    with v2:
        med_ing = df_tab["Ing_Fam_Med_Pond"].iloc[-1] if not df_tab.empty else 0.0
        st.metric("Ingreso familiar mediano real", fmt_num(med_ing, dec=0, prefix="$"))
    with v3:
        st.metric("Registros analizados", fmt_num(len(df_filt), dec=0))

    gv1, gv2 = st.columns(2)
    with gv1:
        mostrar(grafico_evolucion_vulnerabilidad(df_tab), height=420)
    with gv2:
        mostrar(grafico_ingreso_real(df_tab), height=420)

    st.markdown("#### Cuadro por edición — Vulnerabilidad e ingreso real")
    mostrar_tabla(df_tab[["Edicion_Cat", "Hogares_Pond", "Ing_Fam_Med_Pond", "Vuln_Eco_Pond"]], dec=2)

# --- PESTAÑA 2: INDICADOR 2 (SOLVENCIA DEL HOGAR 0–16) ---
with tab_ind2:
    st.subheader(f"Solvencia del hogar · Escala 0–{ESCALA_SOLVENCIA}")
    s1, s2, s3 = st.columns(3)
    with s1:
        st.metric(f"Solvencia actual (0–{ESCALA_SOLVENCIA})", fmt_num(resumen["solv_actual"], dec=2))
    with s2:
        st.metric("Solvencia media + alta", fmt_pct(resumen["pct_media_alta"], dec=1))
    with s3:
        st.metric("Solvencia alta", fmt_pct(resumen["pct_alta"], dec=1))

    gs1, gs2 = st.columns(2)
    with gs1:
        mostrar(grafico_evolucion_solvencia(df_tab), height=420)
    with gs2:
        mostrar(grafico_apilado_estratos(df_dist), height=420)

    st.markdown("#### Distribución por estrato de solvencia (%)")
    mostrar_tabla(df_dist, dec=1)

# --- PESTAÑA 3: INFORME Y DESCARGA PDF (A4) ---
with tab_inf:
    st.subheader("Vista previa del informe y descarga en A4")
    pdf_bytes = generar_pdf_a4(resumen, df_tab)
    st.download_button(
        label="⬇ Descargar informe actualizado (PDF A4)",
        data=pdf_bytes,
        file_name="Informe_EPRES_CeCRE_A4.pdf",
        mime="application/pdf",
    )

    st.markdown('<div class="informe-preview">', unsafe_allow_html=True)
    st.markdown(f"#### 1. Vulnerabilidad económica (Escala 0–{ESCALA_VULNERABILIDAD})")
    st.write(construir_parrafo_vulnerabilidad(resumen))
    st.markdown(f"#### 2. Solvencia del hogar (Escala 0–{ESCALA_SOLVENCIA})")
    st.write(construir_parrafo_solvencia(resumen))
    st.markdown("#### 3. Cuadro sintetizado por edición")
    mostrar_tabla(df_tab, dec=2)
    st.markdown("</div>", unsafe_allow_html=True)
