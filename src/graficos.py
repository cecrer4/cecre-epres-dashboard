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
        )
    )
    fig.update_layout(title="Ingreso Familiar Mediano Real por Edición ($)")
    fig.update_yaxes(tickprefix="$")
    return fig


def grafico_evolucion_solvencia(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig

    fig.add_trace(
        go.Scatter(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Solvencia_Pond"],
            mode="lines+markers",
            name=f"Solvencia ponderada (0–{ESCALA_SOLVENCIA})",
            line=dict(color=PALETA["azul"], width=3),
            marker=dict(size=9, color=PALETA["turquesa"]),
        )
    )
    fig.update_layout(title=f"Evolución del Índice de Solvencia del Hogar (0–{ESCALA_SOLVENCIA})")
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
        title="Distribución de Hogares por Estrato de Solvencia (%)",
    )
    fig.update_yaxes(range=[0, 105], ticksuffix="%")
    return fig
