from __future__ import annotations

import streamlit as st

from src.api_indec import obtener_serie_ipc
from src.cargador_datos import cargar_base_desde_data
from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA
from src.estilo import fmt_num, fmt_pct, inyectar_css, mostrar, mostrar_tabla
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
from src.reporte_pdf import construir_secciones_informe_completo, generar_pdf_a4

st.set_page_config(
    page_title="Monitor Socioeconómico EPRES - CeCRE",
    page_icon="📊",
    layout="wide",
)

inyectar_css()


def _tarjeta_cecre(titulo: str, descripcion: str, color_acento: str) -> None:
    with st.container(border=True):
        st.markdown(
            f"""
            <div style="border-left: 4px solid {color_acento}; padding-left: 10px;">
                <div style="font-weight: 700; color: {color_acento}; font-size: 0.98rem; margin-bottom: 6px;">
                    {titulo}
                </div>
                <div style="color: #1E293B; font-size: 0.90rem; line-height: 1.45;">
                    {descripcion}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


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
if df_filt.empty:
    df_filt = df_proc.copy()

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
            f"**¿Qué mide este indicador?** Resume la exposición de los hogares a tensiones económicas cotidianas a partir de tres componentes: "
            f"(1) **Insuficiencia de ingresos** (0–1 pt: 1 punto si el ingreso no alcanza y existen dificultades en `s4p4_CapacidadAhorro`), "
            f"(2) **Privación alimentaria** (0 o 2 pts: 2 puntos ante respuesta afirmativa en `s4p5_Hambre`) y "
            f"(3) **Asistencia externa** (0–5 pts: 1 punto por cada ayuda afirmativa en planes sociales o allegados en `s4p2_*`)."
        )
        v_c1, v_c2, v_c3, v_c4 = st.columns(4)
        with v_c1:
            _tarjeta_cecre(
                "Sin vulnerabilidad: 0 pts",
                "Hogares sin privación alimentaria, sin asistencia externa ni insuficiencia marcada.",
                PALETA["esmeralda"],
            )
        with v_c2:
            _tarjeta_cecre(
                "Vulnerabilidad baja: 1 a 2 pts",
                "Hogares con tensiones puntuales o señales leves de fragilidad económica.",
                PALETA["turquesa"],
            )
        with v_c3:
            _tarjeta_cecre(
                "Vulnerabilidad intermedia: 3 a 5 pts",
                "Hogares con acumulación moderada de carencias o mayor recurrencia a asistencia.",
                PALETA["acero"],
            )
        with v_c4:
            _tarjeta_cecre(
                f"Vulnerabilidad alta: 6 a {ESCALA_VULNERABILIDAD} pts",
                "Hogares con mayor acumulación de privación alimentaria, asistencia o insuficiencia.",
                PALETA["azul"],
            )

    v1, v2, v3, v4 = st.columns(4)
    with v1:
        st.metric(f"Vulnerabilidad media actual (0–{ESCALA_VULNERABILIDAD})", fmt_num(resumen["vuln_actual"], dec=2))
    with v2:
        st.metric("Sin vulnerabilidad (0 pts)", fmt_pct(resumen["sin_vuln_actual"], dec=1))
    with v3:
        st.metric("Ing. familiar mediano real", fmt_num(resumen["ing_fam_actual"], dec=0, prefix="$"))
    with v4:
        st.metric("Ing. familiar medio real", fmt_num(resumen["ing_fam_media_actual"], dec=0, prefix="$"))

    gv1, gv2 = st.columns(2)
    with gv1:
        mostrar(grafico_evolucion_vulnerabilidad(df_tab), height=390, key="t1_ev_vuln")
    with gv2:
        mostrar(grafico_ingreso_real(df_tab), height=390, key="t1_ing_real")

    gv2b, gv2c = st.columns(2)
    with gv2b:
        mostrar(grafico_ingreso_real_media(df_tab), height=390, key="t1_ing_media")
    with gv2c:
        mostrar(
            grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
            height=390,
            key="t1_ing_gen_media",
        )

    gv3, gv4 = st.columns(2)
    with gv3:
        mostrar(
            grafico_barras_horizontales(
                df_fuentes,
                "Principales Fuentes de Ingreso del Hogar (%)",
                PALETA["azul"],
            ),
            height=390,
            key="t1_fuentes",
        )
    with gv4:
        mostrar(
            grafico_barras_horizontales(
                df_ajuste,
                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                PALETA["turquesa"],
            ),
            height=390,
            key="t1_ajuste",
        )

    gv5, gv6 = st.columns(2)
    with gv5:
        mostrar(
            grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
            height=390,
            key="t1_ing_gen",
        )
    with gv6:
        mostrar(
            grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
            height=390,
            key="t1_ing_edad",
        )

    st.markdown("#### Cuadro por edición — Vulnerabilidad, medias y medianas reales")
    mostrar_tabla(
        df_tab[
            [
                "Edicion_Cat",
                "Casos_N",
                "Vuln_Eco_Pond",
                "Sin_Vuln_Pct",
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
            f"**¿Qué mide este indicador?** Evalúa el respaldo material y financiero del hogar a partir de 4 bloques: "
            f"(1) **Equipamiento y conectividad** (0–8 pts: 1 punto por cada ítem válido en `s4p10_*`, excluyendo moto eléctrica, auto eléctrico y monopatín eléctrico), "
            f"(2) **Movilidad** (`s4p11_Auto`: 0 si no tiene auto, 1 si tiene 1 auto, 2 si tiene 2 autos, 3 si tiene 3 autos), "
            f"(3) **Servicio doméstico** (`s4p13_personalDomestico`: 0 si no tiene y 1 si tiene), "
            f"(4) **Ausencia de ajuste financiero negativo** (0–3 pts: 1 punto por cada respuesta *No* en descapitalización, refinanciamiento y endeudamiento en `s4p3_*`)."
        )
        s_b, s_m, s_a = st.columns(3)
        with s_b:
            _tarjeta_cecre(
                "Solvencia baja: 0 a 5 pts",
                "Menor equipamiento/respaldo relativo o mayor recurrencia a ajustes financieros.",
                PALETA["acero"],
            )
        with s_m:
            _tarjeta_cecre(
                "Solvencia media: 6 a 10 pts",
                "Nivel intermedio de equipamiento, conectividad o estabilidad financiera del hogar.",
                PALETA["turquesa"],
            )
        with s_a:
            _tarjeta_cecre(
                f"Solvencia alta: 11 a {ESCALA_SOLVENCIA} pts",
                "Mayor dotación de bienes/servicios y menor recurrencia a ajustes financieros.",
                PALETA["azul"],
            )

    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.metric(f"Solvencia media actual (0–{ESCALA_SOLVENCIA})", fmt_num(resumen["solv_actual"], dec=2))
    with s2:
        st.metric("Solvencia media + alta", fmt_pct(resumen["pct_media_alta"], dec=1))
    with s3:
        st.metric("Solvencia alta", fmt_pct(resumen["pct_alta"], dec=1))
    with s4:
        st.metric("Media solvencia serie", fmt_num(resumen["solv_media_global"], dec=2))

    gs1, gs2 = st.columns(2)
    with gs1:
        mostrar(grafico_evolucion_solvencia(df_tab), height=390, key="t2_ev_solv")
    with gs2:
        mostrar(grafico_apilado_estratos(df_dist), height=390, key="t2_estratos")

    gs3, gs4 = st.columns(2)
    with gs3:
        mostrar(
            grafico_por_clase(
                df_cls,
                "Vuln_Eco_Pond",
                f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                PALETA["azul"],
                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
            ),
            height=390,
            key="t2_cls_vuln",
        )
    with gs4:
        mostrar(
            grafico_por_clase(
                df_cls,
                "Solvencia_Pond",
                f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                PALETA["esmeralda"],
                y_max=max(float(ESCALA_SOLVENCIA), float(df_cls["Solvencia_Pond"].max() * 1.2)) if not df_cls.empty else float(ESCALA_SOLVENCIA),
            ),
            height=390,
            key="t2_cls_solv",
        )

    gs5, gs6 = st.columns(2)
    with gs5:
        mostrar(
            grafico_por_clase(
                df_cls,
                "Ing_Fam_Media_Pond",
                "Ingreso Familiar Medio Real por Clase Autopercibida ($)",
                PALETA["turquesa"],
                y_max=max(1.0, float(df_cls["Ing_Fam_Media_Pond"].max() * 1.2)) if not df_cls.empty else 1.0,
            ),
            height=390,
            key="t2_cls_ing_media",
        )
    with gs6:
        mostrar(
            grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
            height=390,
            key="t2_ing_edad_media",
        )

    st.markdown("#### Distribución por estrato de solvencia (%)")
    mostrar_tabla(df_dist, dec=1)

    st.markdown("#### Resumen por clase social autopercibida (medias y medianas)")
    mostrar_tabla(df_cls, dec=2)

with tab_inf:
    st.subheader("Informe Técnico y Análisis Socioeconómico — EPRES (CeCRE)")
    pdf_bytes = generar_pdf_a4(
        resumen=resumen,
        df_tab=df_tab,
        df_fuentes=df_fuentes,
        df_ajuste=df_ajuste,
        df_gen=df_gen_tab,
        df_edad=df_edad_tab,
        df_cls=df_cls,
        meta=meta,
        df_dist=df_dist,
        df_ing_gen=df_ing_gen,
        df_ing_edad=df_ing_edad,
        df_ing_gen_media=df_ing_gen_media,
        df_ing_edad_media=df_ing_edad_media,
    )
    st.download_button(
        label="⬇ Descargar informe técnico completo con gráficos (PDF A4)",
        data=pdf_bytes,
        file_name="Informe_Tecnico_Socioeconomico_EPRES_CeCRE.pdf",
        mime="application/pdf",
    )

    secciones_inf = construir_secciones_informe_completo(
        resumen=resumen,
        df_tab=df_tab,
        df_fuentes=df_fuentes,
        df_ajuste=df_ajuste,
        df_gen=df_gen_tab,
        df_edad=df_edad_tab,
        df_cls=df_cls,
        meta=meta,
    )

    with st.container(border=True):
        st.markdown(
            f"**CENTRO COORDINADOR REGIONAL DE ESTADÍSTICA (CeCRE) · CONSEJO ECONÓMICO Y SOCIAL DE RÍO CUARTO**\n\n"
            f"*Período relevado: Ediciones {resumen['ed_anterior']} a {resumen['ed_actual']} "
            f"(N = {fmt_num(resumen['n_total'], 0)} registros) · Base constante: {meta.get('base_monetaria', 'Octubre 2026')} · "
            f"Vulnerabilidad (0–{ESCALA_VULNERABILIDAD}) · Solvencia (0–{ESCALA_SOLVENCIA})*"
        )
        st.divider()

        for idx_sec, sec in enumerate(secciones_inf):
            st.markdown(f"### {sec['titulo']}")
            for p in sec["parrafos"]:
                if p:
                    st.write(p)
            for b in sec["bullets"]:
                st.markdown(f"- {b}")

            if sec["tabla"] == "trayectoria":
                mostrar_tabla(
                    df_tab[
                        [
                            "Edicion_Cat",
                            "Casos_N",
                            "Vuln_Eco_Pond",
                            "Sin_Vuln_Pct",
                            "Vuln_Alta_Pct",
                            "Solvencia_Pond",
                            "Ing_Fam_Med_Pond",
                            "Ing_Fam_Media_Pond",
                        ]
                    ],
                    dec=2,
                )
            elif sec["tabla"] == "genero":
                mostrar_tabla(
                    df_gen_tab[
                        [
                            "s1p2_GeneroEnc",
                            "Casos_N",
                            "Vuln_Eco_Pond",
                            "Solvencia_Pond",
                            "Ing_Fam_Med_Pond",
                            "Ing_Fam_Media_Pond",
                            "Ing_Ind_Med_Pond",
                            "Ing_Ind_Media_Pond",
                        ]
                    ],
                    dec=2,
                )
            elif sec["tabla"] == "clase":
                mostrar_tabla(df_cls, dec=2)

            for idx_g, bloque_g in enumerate(sec.get("graficos", [])):
                pref = f"inf_{idx_sec}_{idx_g}"
                if bloque_g == "fuentes_ajuste":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(
                            grafico_barras_horizontales(
                                df_fuentes,
                                "Principales Fuentes de Ingreso del Hogar (%)",
                                PALETA["azul"],
                            ),
                            height=360,
                            key=f"{pref}_fuentes",
                        )
                    with c2:
                        mostrar(
                            grafico_barras_horizontales(
                                df_ajuste,
                                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                                PALETA["turquesa"],
                            ),
                            height=360,
                            key=f"{pref}_ajuste",
                        )
                elif bloque_g == "evolucion_vuln_ing":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(grafico_evolucion_vulnerabilidad(df_tab), height=360, key=f"{pref}_ev_vuln")
                    with c2:
                        mostrar(grafico_ingreso_real(df_tab), height=360, key=f"{pref}_ing_real")
                elif bloque_g == "evolucion_solv_estratos":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(grafico_evolucion_solvencia(df_tab), height=360, key=f"{pref}_ev_solv")
                    with c2:
                        mostrar(grafico_apilado_estratos(df_dist), height=360, key=f"{pref}_estratos")
                elif bloque_g == "genero_edad":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(
                            grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
                            height=360,
                            key=f"{pref}_ing_gen",
                        )
                    with c2:
                        mostrar(
                            grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
                            height=360,
                            key=f"{pref}_ing_edad",
                        )
                    c3, c4 = st.columns(2)
                    with c3:
                        mostrar(
                            grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
                            height=360,
                            key=f"{pref}_ing_gen_m",
                        )
                    with c4:
                        mostrar(
                            grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
                            height=360,
                            key=f"{pref}_ing_edad_m",
                        )
                elif bloque_g == "clase_social":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(
                            grafico_por_clase(
                                df_cls,
                                "Vuln_Eco_Pond",
                                f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                                PALETA["azul"],
                                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
                            ),
                            height=360,
                            key=f"{pref}_cls_vuln",
                        )
                    with c2:
                        mostrar(
                            grafico_por_clase(
                                df_cls,
                                "Solvencia_Pond",
                                f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                                PALETA["esmeralda"],
                                y_max=max(float(ESCALA_SOLVENCIA), float(df_cls["Solvencia_Pond"].max() * 1.2)) if not df_cls.empty else float(ESCALA_SOLVENCIA),
                            ),
                            height=360,
                            key=f"{pref}_cls_solv",
                        )
