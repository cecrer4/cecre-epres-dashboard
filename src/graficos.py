from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA, PALETA_CECRE


def grafico_evolucion_vulnerabilidad(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig
    y_vals = pd.to_numeric(df_tab["Vuln_Eco_Pond"], errors="coerce").dropna()
    y_top = max(1.0, float(y_vals.max()) * 1.25) if not y_vals.empty else 1.0
    fig.add_trace(
        go.Bar(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Vuln_Eco_Pond"],
            name=f"Vulnerabilidad económica (0–{ESCALA_VULNERABILIDAD})",
            marker_color=PALETA["turquesa"],
            text=df_tab["Vuln_Eco_Pond"].map(lambda v: f"{v:.2f}".replace(".", ",")),
            textposition="outside",
        )
    )
    fig.update_layout(title=f"Vulnerabilidad Económica Ponderada por Edición (0–{ESCALA_VULNERABILIDAD})")
    fig.update_yaxes(range=[0, y_top])
    return fig


def grafico_ingreso_real(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig
    fig.add_trace(
        go.Scatter(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Ing_Fam_Med_Pond"],
            mode="lines+markers",
            name="Ingreso familiar mediano real ($)",
            line=dict(color=PALETA["azul"], width=3),
            marker=dict(size=9, color=PALETA["esmeralda"]),
            fill="tozeroy",
            fillcolor="rgba(0, 151, 178, 0.08)",
        )
    )
    fig.update_layout(title="Mediana Ponderada del Ingreso Familiar Real ($)")
    fig.update_yaxes(tickprefix="$")
    return fig


def grafico_barras_horizontales(df_inc: pd.DataFrame, titulo: str, color: str) -> go.Figure:
    fig = go.Figure()
    if df_inc is None or df_inc.empty:
        return fig
    fig.add_trace(
        go.Bar(
            y=df_inc["Concepto"].astype(str),
            x=df_inc["Pct"],
            orientation="h",
            name="% Hogares (PONDH)",
            marker_color=color,
            text=df_inc["Pct"].map(lambda v: f"{v:.1f}%".replace(".", ",")),
            textposition="outside",
        )
    )
    max_x = max(20.0, float(df_inc["Pct"].max()) * 1.2)
    fig.update_layout(title=titulo)
    fig.update_xaxes(range=[0, max_x], ticksuffix="%")
    return fig


def grafico_evolucion_solvencia(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig
    fig.add_trace(
        go.Bar(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Solvencia_Pond"],
            name=f"Solvencia ponderada (0–{ESCALA_SOLVENCIA})",
            marker_color=PALETA["esmeralda"],
            text=df_tab["Solvencia_Pond"].map(lambda v: f"{v:.2f}".replace(".", ",")),
            textposition="outside",
        )
    )
    fig.update_layout(title=f"Solvencia del Hogar Ponderada por Edición (0–{ESCALA_SOLVENCIA})")
    fig.update_yaxes(range=[0, ESCALA_SOLVENCIA + 1])
    return fig


def grafico_apilado_estratos(df_dist: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_dist is None or df_dist.empty:
        return fig
    cols_estrato = [c for c in df_dist.columns if c != "Edicion_Cat"]
    for idx, col in enumerate(cols_estrato):
        fig.add_trace(
            go.Bar(
                x=df_dist["Edicion_Cat"].astype(str),
                y=df_dist[col],
                name=str(col),
                marker_color=PALETA_CECRE[idx % len(PALETA_CECRE)],
            )
        )
    fig.update_layout(
        barmode="stack",
        title="Composición de Hogares por Estrato de Solvencia (% PONDH)",
    )
    fig.update_yaxes(range=[0, 105], ticksuffix="%")
    return fig


def grafico_multiserie_dimension(df_ser: pd.DataFrame, titulo: str) -> go.Figure:
    fig = go.Figure()
    if df_ser is None or df_ser.empty:
        return fig
    cols = [c for c in df_ser.columns if c != "Edicion_Cat"]
    for idx, col in enumerate(cols):
        fig.add_trace(
            go.Scatter(
                x=df_ser["Edicion_Cat"].astype(str),
                y=df_ser[col],
                mode="lines+markers",
                name=str(col),
                line=dict(color=PALETA_CECRE[idx % len(PALETA_CECRE)], width=2.5),
                marker=dict(size=8),
            )
        )
    fig.update_layout(title=titulo)
    fig.update_yaxes(tickprefix="$")
    return fig


def grafico_por_clase(df_cls: pd.DataFrame, col_y: str, titulo: str, color: str, y_max: float) -> go.Figure:
    fig = go.Figure()
    if df_cls is None or df_cls.empty:
        return fig
    fig.add_trace(
        go.Bar(
            x=df_cls["Clase"].astype(str),
            y=df_cls[col_y],
            name=titulo,
            marker_color=color,
            text=df_cls[col_y].map(lambda v: f"{v:.2f}".replace(".", ",")),
            textposition="outside",
        )
    )
    fig.update_layout(title=titulo)
    fig.update_yaxes(range=[0, y_max])
    return fig
