from __future__ import annotations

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
from src.reporte_pdf import construir_secciones_informe_completo, generar_pdf_a4

st.set_page_config(
    page_title="Monitor Socioeconómico EPRES - CeCRE",
    page_icon="📊",
    layout="wide",
)

inyectar_css()


@st.dialog("Vista ampliada del gráfico", width="large")
def _abrir_grafico_ampliado(titulo: str, fig_dict: dict) -> None:
    import plotly.graph_objects as go

    st.markdown(f"#### {titulo}")
    fig_modal = go.Figure(fig_dict)
    fig_modal.update_layout(height=620)
    st.plotly_chart(
        fig_modal,
        use_container_width=True,
        config={
            "displaylogo": False,
            "responsive": True,
            "modeBarButtonsToAdd": ["toggleSpikelines"],
        },
    )


def _mostrar_grafico_con_ampliar(fig, titulo: str, key: str, height: int = 390) -> None:
    with st.container(border=True):
        col_btn, _ = st.columns([0.28, 0.72])
        with col_btn:
            if st.button("⛶ Ampliar gráfico", key=f"btn_{key}", use_container_width=True):
                st.session_state["_grafico_modal_titulo"] = titulo
                st.session_state["_grafico_modal_dict"] = fig.to_dict() if fig is not None else {}
                _abrir_grafico_ampliado(
                    st.session_state["_grafico_modal_titulo"],
                    st.session_state["_grafico_modal_dict"],
                )
        st.plotly_chart(
            fig,
            height=height,
            use_container_width=True,
            key=key,
            config={
                "displaylogo": False,
                "responsive": True,
            },
        )


def _grilla_tarjetas_cecre(tarjetas: list[tuple[str, str, str]]) -> None:
    cards_html = []
    for titulo, descripcion, color_acento in tarjetas:
        cards_html.append(
            f"""
            <div style="
                flex: 1 1 215px;
                min-width: 215px;
                box-sizing: border-box;
                background: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-left: 5px solid {color_acento};
                border-radius: 10px;
                padding: 16px 18px;
                min-height: 136px;
                display: flex;
                flex-direction: column;
                justify-content: flex-start;
            ">
                <div style="
                    font-weight: 700;
                    color: {color_acento};
                    font-size: 0.98rem;
                    line-height: 1.35;
                    margin-bottom: 9px;
                ">
                    {titulo}
                </div>
                <div style="
                    color: #1E293B;
                    font-size: 0.90rem;
                    line-height: 1.55;
                ">
                    {descripcion}
                </div>
            </div>
            """
        )

    st.markdown(
        f"""
        <div style="
            display: flex;
            flex-wrap: wrap;
            gap: 14px;
            margin-top: 12px;
            margin-bottom: 8px;
            align-items: stretch;
        ">
            {''.join(cards_html)}
        </div>
        """,
        unsafe_allow_html=True,
    )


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
            "(1) **Insuficiencia de ingresos** (0–1 pt: 1 punto si el ingreso no alcanza y existen dificultades en capacidad de ahorro), "
            "(2) **Privación alimentaria** (0 o 2 pts: 2 puntos ante respuesta afirmativa en cuanto a falta de alimento) y "
            "(3) **Asistencia externa** (0–5 pts: 1 punto por cada ayuda afirmativa en planes sociales o allegados)."
        )
        _grilla_tarjetas_cecre(
            [
                (
                    "Sin vulnerabilidad: 0 pts",
                    "Hogares sin privación alimentaria, sin asistencia externa ni insuficiencia marcada.",
                    PALETA["esmeralda"],
                ),
                (
                    "Vulnerabilidad baja: 1 a 2 pts",
                    "Hogares con tensiones puntuales o señales leves de fragilidad económica.",
                    PALETA["turquesa"],
                ),
                (
                    "Vulnerabilidad intermedia: 3 a 5 pts",
                    "Hogares con acumulación moderada de carencias o mayor recurrencia a asistencia.",
                    PALETA["acero"],
                ),
                (
                    f"Vulnerabilidad alta: 6 a {ESCALA_VULNERABILIDAD} pts",
                    "Hogares con mayor acumulación de privación alimentaria, asistencia o insuficiencia.",
                    PALETA["azul"],
                ),
            ]
        )

    v1, v2, v3, v4, v5 = st.columns(5)
    with v1:
        st.metric(f"Vulnerabilidad media actual (0–{ESCALA_VULNERABILIDAD})", fmt_num(resumen["vuln_actual"], dec=2))
    with v2:
        st.metric("Sin vulnerabilidad (0 pts)", fmt_pct(resumen["sin_vuln_actual"], dec=1))
    with v3:
        st.metric("Ing. familiar mediano real", fmt_num(resumen["ing_fam_actual"], dec=0, prefix="$"))
    with v4:
        st.metric("Ing. familiar medio real", fmt_num(resumen["ing_fam_media_actual"], dec=0, prefix="$"))
    with v5:
        st.metric(
            "Ing. per cápita medio real",
            fmt_num(ing_pc_prom, dec=0, prefix="$") if ing_pc_prom is not None else "N/D",
        )

    gv1, gv2 = st.columns(2)
    with gv1:
        _mostrar_grafico_con_ampliar(
            grafico_evolucion_vulnerabilidad(df_tab),
            f"Vulnerabilidad Económica Media Ponderada por Edición (0–{ESCALA_VULNERABILIDAD})",
            key="t1_ev_vuln",
            height=390,
        )
    with gv2:
        _mostrar_grafico_con_ampliar(
            grafico_ingreso_real(df_tab),
            "Ingreso Familiar Real: Mediana vs. Media Ponderada ($)",
            key="t1_ing_real",
            height=390,
        )

    gv2b, gv2c = st.columns(2)
    with gv2b:
        _mostrar_grafico_con_ampliar(
            grafico_ingreso_real_media(df_tab),
            "Media Ponderada del Ingreso Familiar Real por Edición ($)",
            key="t1_ing_media",
            height=390,
        )
    with gv2c:
        _mostrar_grafico_con_ampliar(
            grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
            "Media Ingreso Individual Real por Género ($)",
            key="t1_ing_gen_media",
            height=390,
        )

    gv3, gv4 = st.columns(2)
    with gv3:
        _mostrar_grafico_con_ampliar(
            grafico_barras_horizontales(
                df_fuentes,
                "Principales Fuentes de Ingreso del Hogar (%)",
                PALETA["azul"],
            ),
            "Principales Fuentes de Ingreso del Hogar (%)",
            key="t1_fuentes",
            height=390,
        )
    with gv4:
        _mostrar_grafico_con_ampliar(
            grafico_barras_horizontales(
                df_ajuste,
                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                PALETA["turquesa"],
            ),
            "Estrategias de Ajuste o Ayuda del Hogar (%)",
            key="t1_ajuste",
            height=390,
        )

    gv5, gv6 = st.columns(2)
    with gv5:
        _mostrar_grafico_con_ampliar(
            grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
            "Mediana Ingreso Individual Real por Género ($)",
            key="t1_ing_gen",
            height=390,
        )
    with gv6:
        _mostrar_grafico_con_ampliar(
            grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
            "Mediana Ingreso Familiar Real por Tramo Etario ($)",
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
        _grilla_tarjetas_cecre(
            [
                (
                    "Solvencia baja: 0 a 5 pts",
                    "Menor equipamiento o respaldo relativo y mayor recurrencia a ajustes financieros.",
                    PALETA["acero"],
                ),
                (
                    "Solvencia media: 6 a 10 pts",
                    "Nivel intermedio de equipamiento, conectividad o estabilidad financiera del hogar.",
                    PALETA["turquesa"],
                ),
                (
                    f"Solvencia alta: 11 a {ESCALA_SOLVENCIA} pts",
                    "Mayor dotación de bienes y servicios y menor recurrencia a ajustes financieros.",
                    PALETA["azul"],
                ),
            ]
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
        _mostrar_grafico_con_ampliar(
            grafico_evolucion_solvencia(df_tab),
            f"Solvencia del Hogar Media Ponderada por Edición (0–{ESCALA_SOLVENCIA})",
            key="t2_ev_solv",
            height=390,
        )
    with gs2:
        _mostrar_grafico_con_ampliar(
            grafico_apilado_estratos(df_dist),
            "Composición de Hogares por Estrato de Solvencia (% PONDH)",
            key="t2_estratos",
            height=390,
        )

    gs3, gs4 = st.columns(2)
    with gs3:
        _mostrar_grafico_con_ampliar(
            grafico_por_clase(
                df_cls,
                "Vuln_Eco_Pond",
                f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                PALETA["azul"],
                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
            ),
            f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
            key="t2_cls_vuln",
            height=390,
        )
    with gs4:
        _mostrar_grafico_con_ampliar(
            grafico_por_clase(
                df_cls,
                "Solvencia_Pond",
                f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                PALETA["esmeralda"],
                y_max=max(float(ESCALA_SOLVENCIA), float(df_cls["Solvencia_Pond"].max() * 1.2)) if not df_cls.empty else float(ESCALA_SOLVENCIA),
            ),
            f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
            key="t2_cls_solv",
            height=390,
        )

    gs5, gs6 = st.columns(2)
    with gs5:
        _mostrar_grafico_con_ampliar(
            grafico_por_clase(
                df_cls,
                "Ing_Fam_Media_Pond",
                "Ingreso Familiar Medio Real por Clase Autopercibida ($)",
                PALETA["turquesa"],
                y_max=max(1.0, float(df_cls["Ing_Fam_Media_Pond"].max() * 1.2)) if not df_cls.empty else 1.0,
            ),
            "Ingreso Familiar Medio Real por Clase Autopercibida ($)",
            key="t2_cls_ing_media",
            height=390,
        )
    with gs6:
        _mostrar_grafico_con_ampliar(
            grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
            "Media Ingreso Familiar Real por Tramo Etario ($)",
            key="t2_ing_edad_media",
            height=390,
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
                        _mostrar_grafico_con_ampliar(
                            grafico_barras_horizontales(
                                df_fuentes,
                                "Principales Fuentes de Ingreso del Hogar (%)",
                                PALETA["azul"],
                            ),
                            "Principales Fuentes de Ingreso del Hogar (%)",
                            key=f"{pref}_fuentes",
                            height=360,
                        )
                    with c2:
                        _mostrar_grafico_con_ampliar(
                            grafico_barras_horizontales(
                                df_ajuste,
                                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                                PALETA["turquesa"],
                            ),
                            "Estrategias de Ajuste o Ayuda del Hogar (%)",
                            key=f"{pref}_ajuste",
                            height=360,
                        )
                elif bloque_g == "evolucion_vuln_ing":
                    c1, c2 = st.columns(2)
                    with c1:
                        _mostrar_grafico_con_ampliar(
                            grafico_evolucion_vulnerabilidad(df_tab),
                            f"Vulnerabilidad Económica Media Ponderada por Edición (0–{ESCALA_VULNERABILIDAD})",
                            key=f"{pref}_ev_vuln",
                            height=360,
                        )
                    with c2:
                        _mostrar_grafico_con_ampliar(
                            grafico_ingreso_real(df_tab),
                            "Ingreso Familiar Real: Mediana vs. Media Ponderada ($)",
                            key=f"{pref}_ing_real",
                            height=360,
                        )
                elif bloque_g == "evolucion_solv_estratos":
                    c1, c2 = st.columns(2)
                    with c1:
                        _mostrar_grafico_con_ampliar(
                            grafico_evolucion_solvencia(df_tab),
                            f"Solvencia del Hogar Media Ponderada por Edición (0–{ESCALA_SOLVENCIA})",
                            key=f"{pref}_ev_solv",
                            height=360,
                        )
                    with c2:
                        _mostrar_grafico_con_ampliar(
                            grafico_apilado_estratos(df_dist),
                            "Composición de Hogares por Estrato de Solvencia (% PONDH)",
                            key=f"{pref}_estratos",
                            height=360,
                        )
                elif bloque_g == "genero_edad":
                    c1, c2 = st.columns(2)
                    with c1:
                        _mostrar_grafico_con_ampliar(
                            grafico_multiserie_dimension(df_ing_gen, "Mediana Ingreso Individual Real por Género ($)"),
                            "Mediana Ingreso Individual Real por Género ($)",
                            key=f"{pref}_ing_gen",
                            height=360,
                        )
                    with c2:
                        _mostrar_grafico_con_ampliar(
                            grafico_multiserie_dimension(df_ing_edad, "Mediana Ingreso Familiar Real por Tramo Etario ($)"),
                            "Mediana Ingreso Familiar Real por Tramo Etario ($)",
                            key=f"{pref}_ing_edad",
                            height=360,
                        )
                    c3, c4 = st.columns(2)
                    with c3:
                        _mostrar_grafico_con_ampliar(
                            grafico_multiserie_dimension(df_ing_gen_media, "Media Ingreso Individual Real por Género ($)"),
                            "Media Ingreso Individual Real por Género ($)",
                            key=f"{pref}_ing_gen_m",
                            height=360,
                        )
                    with c4:
                        _mostrar_grafico_con_ampliar(
                            grafico_multiserie_dimension(df_ing_edad_media, "Media Ingreso Familiar Real por Tramo Etario ($)"),
                            "Media Ingreso Familiar Real por Tramo Etario ($)",
                            key=f"{pref}_ing_edad_m",
                            height=360,
                        )
                elif bloque_g == "clase_social":
                    c1, c2 = st.columns(2)
                    with c1:
                        _mostrar_grafico_con_ampliar(
                            grafico_por_clase(
                                df_cls,
                                "Vuln_Eco_Pond",
                                f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                                PALETA["azul"],
                                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
                            ),
                            f"Vulnerabilidad Media por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                            key=f"{pref}_cls_vuln",
                            height=360,
                        )
                    with c2:
                        _mostrar_grafico_con_ampliar(
                            grafico_por_clase(
                                df_cls,
                                "Solvencia_Pond",
                                f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                                PALETA["esmeralda"],
                                y_max=max(float(ESCALA_SOLVENCIA), float(df_cls["Solvencia_Pond"].max() * 1.2)) if not df_cls.empty else float(ESCALA_SOLVENCIA),
                            ),
                            f"Solvencia Media por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                            key=f"{pref}_cls_solv",
                            height=360,
                        )
