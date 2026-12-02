from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from src.config import ESCALA_SOLVENCIA, ESCALA_VULNERABILIDAD, PALETA, PALETA_CECRE


def _fmt_pesos_etq(v) -> str:
    if v is None or pd.isna(v):
        return ""
    return f"${float(v):,.0f}".replace(",", "§").replace(".", ",").replace("§", ".")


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
            name=f"Vulnerabilidad media ponderada (0–{ESCALA_VULNERABILIDAD})",
            marker_color=PALETA["turquesa"],
            text=df_tab["Vuln_Eco_Pond"].map(lambda v: f"{v:.2f}".replace(".", ",") if pd.notna(v) else ""),
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(title=f"Vulnerabilidad Económica Media Ponderada por Edición (0–{ESCALA_VULNERABILIDAD})")
    fig.update_yaxes(range=[0, y_top])
    return fig


def grafico_ingreso_real(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig

    x_cats = df_tab["Edicion_Cat"].astype(str).tolist()
    med_vals = pd.to_numeric(df_tab["Ing_Fam_Med_Pond"], errors="coerce").tolist()
    has_media = "Ing_Fam_Media_Pond" in df_tab.columns
    media_vals = (
        pd.to_numeric(df_tab["Ing_Fam_Media_Pond"], errors="coerce").tolist()
        if has_media
        else [None] * len(x_cats)
    )

    n = len(x_cats)
    pos_med: list[str] = []
    pos_media: list[str] = []

    for i in range(n):
        v1 = med_vals[i]
        v2 = media_vals[i] if has_media else None

        if v2 is None or pd.isna(v2):
            if i == 0:
                pos_med.append("top right")
            elif i == n - 1:
                pos_med.append("top left")
            else:
                pos_med.append("top center")
            continue

        if pd.notna(v1) and pd.notna(v2):
            if float(v2) >= float(v1):
                if i == 0:
                    pos_media.append("top right")
                    pos_med.append("bottom right")
                elif i == n - 1:
                    pos_media.append("top left")
                    pos_med.append("bottom left")
                else:
                    pos_media.append("top center")
                    pos_med.append("bottom center")
            else:
                if i == 0:
                    pos_med.append("top right")
                    pos_media.append("bottom right")
                elif i == n - 1:
                    pos_med.append("top left")
                    pos_media.append("bottom left")
                else:
                    pos_med.append("top center")
                    pos_media.append("bottom center")
        else:
            pos_med.append("top center")
            pos_media.append("bottom center")

    todos_y = [float(v) for v in (med_vals + (media_vals if has_media else [])) if v is not None and pd.notna(v)]
    if todos_y:
        y_min = max(0.0, min(todos_y) * 0.78)
        y_max = max(todos_y) * 1.15
    else:
        y_min, y_max = 0.0, 1.0

    fig.add_trace(
        go.Scatter(
            x=x_cats,
            y=med_vals,
            mode="lines+markers+text",
            name="Mediana ponderada ($)",
            text=[_fmt_pesos_etq(v) for v in med_vals],
            textposition=pos_med,
            textfont=dict(size=10.5, color="#0F172A"),
            cliponaxis=False,
            line=dict(color=PALETA["azul"], width=3),
            marker=dict(size=8, color=PALETA["azul"]),
        )
    )

    if has_media:
        fig.add_trace(
            go.Scatter(
                x=x_cats,
                y=media_vals,
                mode="lines+markers+text",
                name="Media ponderada ($)",
                text=[_fmt_pesos_etq(v) for v in media_vals],
                textposition=pos_media,
                textfont=dict(size=10.5, color="#0F172A"),
                cliponaxis=False,
                line=dict(color=PALETA["esmeralda"], width=2.5, dash="dash"),
                marker=dict(size=8, color=PALETA["esmeralda"]),
            )
        )

    fig.update_layout(
        title="Ingreso Familiar Real: Mediana vs. Media Ponderada ($)",
        margin=dict(l=65, r=35, t=60, b=55),
    )
    fig.update_yaxes(range=[y_min, y_max], tickprefix="$")
    return fig


def grafico_ingreso_real_media(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty or "Ing_Fam_Media_Pond" not in df_tab.columns:
        return fig
    y_vals = pd.to_numeric(df_tab["Ing_Fam_Media_Pond"], errors="coerce").dropna()
    y_top = float(y_vals.max()) * 1.22 if not y_vals.empty else 1.0
    fig.add_trace(
        go.Bar(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Ing_Fam_Media_Pond"],
            name="Ingreso familiar medio real ($)",
            marker_color=PALETA["azul"],
            text=[_fmt_pesos_etq(v) for v in df_tab["Ing_Fam_Media_Pond"]],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(title="Media Ponderada del Ingreso Familiar Real por Edición ($)")
    fig.update_yaxes(range=[0, y_top], tickprefix="$")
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
            text=df_inc["Pct"].map(lambda v: f"{v:.1f}%".replace(".", ",") if pd.notna(v) else ""),
            textposition="outside",
            cliponaxis=False,
        )
    )
    max_x = max(20.0, float(df_inc["Pct"].max()) * 1.22)
    fig.update_layout(title=titulo)
    fig.update_xaxes(range=[0, max_x], ticksuffix="%")
    return fig


def grafico_evolucion_solvencia(df_tab: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if df_tab is None or df_tab.empty:
        return fig
    y_vals = pd.to_numeric(df_tab["Solvencia_Pond"], errors="coerce").dropna()
    y_top = max(float(ESCALA_SOLVENCIA) * 0.75, float(y_vals.max()) * 1.22) if not y_vals.empty else float(ESCALA_SOLVENCIA)
    fig.add_trace(
        go.Bar(
            x=df_tab["Edicion_Cat"].astype(str),
            y=df_tab["Solvencia_Pond"],
            name=f"Solvencia media ponderada (0–{ESCALA_SOLVENCIA})",
            marker_color=PALETA["esmeralda"],
            text=df_tab["Solvencia_Pond"].map(lambda v: f"{v:.2f}".replace(".", ",") if pd.notna(v) else ""),
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(title=f"Solvencia del Hogar Media Ponderada por Edición (0–{ESCALA_SOLVENCIA})")
    fig.update_yaxes(range=[0, y_top])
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
                text=df_dist[col].map(lambda v: f"{v:.1f}%".replace(".", ",") if pd.notna(v) and v >= 6.0 else ""),
                textposition="inside",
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
                marker=dict(size=7),
            )
        )
    fig.update_layout(title=titulo)
    fig.update_yaxes(tickprefix="$")
    return fig


def grafico_por_clase(df_cls: pd.DataFrame, col_y: str, titulo: str, color: str, y_max: float) -> go.Figure:
    fig = go.Figure()
    if df_cls is None or df_cls.empty or col_y not in df_cls.columns:
        return fig
    es_pesos = "$" in titulo or "Ing" in col_y
    etiquetas = (
        [_fmt_pesos_etq(v) for v in df_cls[col_y]]
        if es_pesos
        else df_cls[col_y].map(lambda v: f"{v:.2f}".replace(".", ",") if pd.notna(v) else "")
    )
    fig.add_trace(
        go.Bar(
            x=df_cls["Clase"].astype(str),
            y=df_cls[col_y],
            name=titulo,
            marker_color=color,
            text=etiquetas,
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(title=titulo)
    fig.update_yaxes(range=[0, y_max], tickprefix="$" if es_pesos else None)
    return fig
