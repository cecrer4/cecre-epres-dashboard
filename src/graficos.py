import plotly.graph_objects as go
import pandas as pd
from src.config import COLORES_SERIE, PALETA_CECRE


def _layout_base(fig: go.Figure, titulo: str, y_titulo: str = "", rango_y=None) -> go.Figure:
    fig.update_layout(
        title=dict(text=titulo, font=dict(family="Noto Sans, sans-serif", size=16, color=PALETA_CECRE["texto"]), x=0),
        font=dict(family="Noto Sans, sans-serif", size=12, color=PALETA_CECRE["texto"]),
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=20, r=20, t=55, b=30),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
    )
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1", title=None)
    fig.update_yaxes(
        showgrid=True,
        gridcolor=PALETA_CECRE["grilla"],
        gridwidth=1,
        linecolor="#CBD5E1",
        title=y_titulo,
        range=rango_y,
    )
    return fig


def grafico_linea_ingresos(df_edicion: pd.DataFrame, periodo_base_txt: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df_edicion["Edicion_Cat"],
        y=df_edicion["Ing_Fam_Med_Pond"],
        name="Ingreso Familiar Real",
        mode="lines+markers+text",
        text=[f"${v/1e6:.2f}M" if pd.notna(v) else "" for v in df_edicion["Ing_Fam_Med_Pond"]],
        textposition="top center",
        line=dict(color=PALETA_CECRE["azul"], width=3),
        marker=dict(size=9),
        fill="tozeroy",
        fillcolor="rgba(0, 151, 178, 0.10)",
        hovertemplate="Edición %{x}<br>Ingreso Familiar: $%{y:,.0f}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=df_edicion["Edicion_Cat"],
        y=df_edicion["Ing_Ind_Med_Pond"],
        name="Ingreso Individual Real",
        mode="lines+markers",
        line=dict(color=PALETA_CECRE["esmeralda"], width=2.5, dash="dot"),
        marker=dict(size=8),
        hovertemplate="Edición %{x}<br>Ingreso Individual: $%{y:,.0f}<extra></extra>",
    ))
    ymax = df_edicion["Ing_Fam_Med_Pond"].max() * 1.22 if not df_edicion.empty else None
    return _layout_base(
        fig,
        f"Mediana Ponderada del Ingreso Real ($ constantes de {periodo_base_txt})",
        "Pesos constantes ($)",
        rango_y=[0, ymax] if pd.notna(ymax) else None,
    )


def grafico_barras_indicador(df_ed: pd.DataFrame, col_y: str, titulo: str, color: str, y_max: float) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=df_ed["Edicion_Cat"],
        y=df_ed[col_y],
        marker_color=color,
        text=[f"{v:.2f}" if pd.notna(v) else "" for v in df_ed[col_y]],
        textposition="outside",
        width=0.5,
        hovertemplate="Edición %{x}<br>Puntaje medio: %{y:.2f}<extra></extra>",
    ))
    return _layout_base(fig, titulo, "Media ponderada (PONDH)", rango_y=[0, y_max])


def grafico_apilado_niveles(df_dist: pd.DataFrame, columnas: list[str], colores: list[str], titulo: str) -> go.Figure:
    fig = go.Figure()
    for col, color in zip(columnas, colores):
        if col not in df_dist.columns:
            continue
        fig.add_trace(go.Bar(
            x=df_dist["Edicion"],
            y=df_dist[col],
            name=col,
            marker_color=color,
            text=[f"{v:.0f}%" if pd.notna(v) and v >= 6 else "" for v in df_dist[col]],
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(color="white", size=12),
            width=0.52,
            hovertemplate="%{x} — " + col + ": %{y:.1f}%<extra></extra>",
        ))
    fig.update_layout(barmode="stack")
    return _layout_base(fig, titulo, "% de hogares (PONDH)", rango_y=[0, 102])


def grafico_barras_horizontales(df_cat: pd.DataFrame, col_x: str, col_y: str, titulo: str, color: str) -> go.Figure:
    fig = go.Figure(go.Bar(
        x=df_cat[col_x],
        y=df_cat[col_y],
        orientation="h",
        marker_color=color,
        text=[f" {v:.1f}%" for v in df_cat[col_x]],
        textposition="outside",
        hovertemplate="%{y}: %{x:.1f}%<extra></extra>",
    ))
    xmax = df_cat[col_x].max() * 1.22 if not df_cat.empty else 100
    fig = _layout_base(fig, titulo)
    fig.update_xaxes(visible=False, range=[0, xmax])
    fig.update_yaxes(showgrid=False, linecolor="rgba(0,0,0,0)")
    return fig


def grafico_clase_social(df_clase: pd.DataFrame, col_y: str, titulo: str, color: str, y_max: float) -> go.Figure:
    orden = ["Media Alta", "Media", "Media Baja", "Baja"]
    df_ord = df_clase.set_index("s4p8_Clase").reindex([c for c in orden if c in df_clase["s4p8_Clase"].values]).reset_index()
    fig = go.Figure(go.Bar(
        x=df_ord["s4p8_Clase"],
        y=df_ord[col_y],
        marker_color=color,
        text=[f"{v:.2f}" if pd.notna(v) else "" for v in df_ord[col_y]],
        textposition="outside",
        width=0.48,
    ))
    return _layout_base(fig, titulo, "Media ponderada (PONDH)", rango_y=[0, y_max])


def grafico_evolucion_multiserie(df_evol: pd.DataFrame, columnas: list[str], titulo: str, y_titulo: str) -> go.Figure:
    fig = go.Figure()
    for i, col in enumerate(columnas):
        if col not in df_evol.columns:
            continue
        fig.add_trace(go.Scatter(
            x=df_evol["Edicion"],
            y=df_evol[col],
            name=col,
            mode="lines+markers",
            line=dict(color=COLORES_SERIE[i % len(COLORES_SERIE)], width=2.5),
            marker=dict(size=7),
        ))
    return _layout_base(fig, titulo, y_titulo)
