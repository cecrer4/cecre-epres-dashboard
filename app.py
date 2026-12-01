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

        for sec in secciones_inf:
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
                            "Ing_Ind_Med_Pond",
                        ]
                    ],
                    dec=2,
                )
            elif sec["tabla"] == "clase":
                mostrar_tabla(df_cls, dec=2)

            for bloque_g in sec.get("graficos", []):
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
                        )
                    with c2:
                        mostrar(
                            grafico_barras_horizontales(
                                df_ajuste,
                                "Estrategias de Ajuste o Ayuda del Hogar (%)",
                                PALETA["turquesa"],
                            ),
                            height=360,
                        )
                elif bloque_g == "evolucion_vuln_ing":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(grafico_evolucion_vulnerabilidad(df_tab), height=360)
                    with c2:
                        mostrar(grafico_ingreso_real(df_tab), height=360)
                elif bloque_g == "evolucion_solv_estratos":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(grafico_evolucion_solvencia(df_tab), height=360)
                    with c2:
                        mostrar(grafico_apilado_estratos(df_dist), height=360)
                elif bloque_g == "genero_edad":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(grafico_multiserie_dimension(df_ing_gen, "Ingreso Individual Real por Género ($)"), height=360)
                    with c2:
                        mostrar(grafico_multiserie_dimension(df_ing_edad, "Ingreso Familiar Real por Tramo Etario ($)"), height=360)
                elif bloque_g == "clase_social":
                    c1, c2 = st.columns(2)
                    with c1:
                        mostrar(
                            grafico_por_clase(
                                df_cls,
                                "Vuln_Eco_Pond",
                                f"Vulnerabilidad Económica por Clase Autopercibida (0–{ESCALA_VULNERABILIDAD})",
                                PALETA["azul"],
                                y_max=max(2.2, float(df_cls["Vuln_Eco_Pond"].max() * 1.2)) if not df_cls.empty else 2.2,
                            ),
                            height=360,
                        )
                    with c2:
                        mostrar(
                            grafico_por_clase(
                                df_cls,
                                "Solvencia_Pond",
                                f"Solvencia del Hogar por Clase Autopercibida (0–{ESCALA_SOLVENCIA})",
                                PALETA["esmeralda"],
                                y_max=float(ESCALA_SOLVENCIA + 1),
                            ),
                            height=360,
                        )
