"""Builders puros de gráficos Plotly com suporte a Light/Dark e acessibilidade."""

from __future__ import annotations

import copy

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.config import (
    HISTORICAL_MILESTONES,
    REGION_COLORS,
    SECTOR_SHORT_LABELS,
    THEME_TOKENS,
    UF_METRIC_META,
)
from src.data_service import format_quarter_label


def _theme(theme_name: str) -> dict[str, str]:
    return THEME_TOKENS["dark"] if theme_name == "dark" else THEME_TOKENS["light"]


def _signed_ring_area(ring: list[list[float]]) -> float:
    """Calcula a área assinada de um anel GeoJSON no plano lon/lat."""
    if len(ring) < 3:
        return 0.0
    area = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[i + 1][0], ring[i + 1][1]
        area += (x1 * y2) - (x2 * y1)
    return area / 2.0


def _ensure_ring_winding(ring: list[list[float]], clockwise: bool) -> list[list[float]]:
    """Garante sentido horário (área < 0) para anel exterior ou anti-horário para furo."""
    area = _signed_ring_area(ring)
    if (clockwise and area > 0) or (not clockwise and area < 0):
        return list(reversed(ring))
    return ring


def _rewind_geojson_for_plotly(geojson: dict) -> dict:
    """Reorienta anéis GeoJSON para o padrão d3-geo/Plotly (exterior CW, interior CCW)."""
    if not geojson or not geojson.get("features"):
        return geojson

    rewound = copy.deepcopy(geojson)
    for feat in rewound.get("features", []):
        geom = feat.get("geometry") or {}
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        if not coords:
            continue
        if gtype == "Polygon":
            geom["coordinates"] = [
                _ensure_ring_winding(ring, clockwise=(idx == 0))
                for idx, ring in enumerate(coords)
            ]
        elif gtype == "MultiPolygon":
            geom["coordinates"] = [
                [
                    _ensure_ring_winding(ring, clockwise=(idx == 0))
                    for idx, ring in enumerate(poly)
                ]
                for poly in coords
            ]
    return rewound


def _apply_base_layout(fig: go.Figure, theme_name: str, height: int = 410, margin: dict | None = None) -> go.Figure:
    tok = _theme(theme_name)
    fig.update_layout(
        paper_bgcolor=tok["paper_bg"],
        plot_bgcolor=tok["plot_bg"],
        font=dict(
            family="Geist, -apple-system, BlinkMacSystemFont, sans-serif",
            size=12,
            color=tok["text"],
        ),
        height=height,
        margin=margin or dict(l=48, r=20, t=24, b=44),
        hoverlabel=dict(
            bgcolor=tok["hover_bg"],
            bordercolor=tok["band_border"],
            font=dict(family="Geist, sans-serif", color=tok["hover_text"], size=12),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(family="Geist, sans-serif", color=tok["muted"], size=11),
        ),
    )
    fig.update_xaxes(
        zeroline=False,
        tickfont=dict(family="Geist Mono, monospace", size=11, color=tok["muted"]),
    )
    fig.update_yaxes(
        zeroline=False,
        tickfont=dict(family="Geist Mono, monospace", size=11, color=tok["muted"]),
    )
    return fig


def _add_milestones(fig: go.Figure, tok: dict[str, str], min_date: pd.Timestamp, max_date: pd.Timestamp) -> None:
    """Adiciona faixas discretas de contexto histórico acima da área de plotagem."""
    for m in HISTORICAL_MILESTONES:
        x0 = pd.to_datetime(m["x0"])
        x1 = pd.to_datetime(m["x1"])
        if x1 < min_date or x0 > max_date:
            continue
        clipped_x0 = max(x0, min_date)
        clipped_x1 = min(x1, max_date)
        fig.add_vrect(
            x0=clipped_x0,
            x1=clipped_x1,
            fillcolor=tok["band"],
            line_width=0,
            layer="below",
        )
        mid_x = clipped_x0 + (clipped_x1 - clipped_x0) / 2
        fig.add_annotation(
            x=mid_x,
            y=1.02,
            yref="paper",
            yanchor="bottom",
            text=m["label"],
            showarrow=False,
            font=dict(size=10, family="Geist Mono, monospace", color=tok["muted"]),
            bgcolor="rgba(0,0,0,0)",
            borderwidth=0,
            opacity=0.9,
        )


def _empty_figure(message: str, theme_name: str, height: int = 380) -> go.Figure:
    tok = _theme(theme_name)
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font=dict(size=13, color=tok["muted"]),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _apply_base_layout(fig, theme_name, height=height)


def build_macro_policy_chart(macro_df: pd.DataFrame, year_range: list[int], theme_name: str = "light") -> go.Figure:
    """Vis 1: Selic (% a.a.), IPCA 12m (%) e Juro Real ex-post com marcos históricos."""
    tok = _theme(theme_name)
    sub = macro_df[(macro_df["year"] >= year_range[0]) & (macro_df["year"] <= year_range[1])].copy()
    sub = sub.dropna(subset=["selic", "ipca_12m"], how="all")
    if sub.empty:
        return _empty_figure("Sem séries monetárias para o período selecionado.", theme_name)

    fig = go.Figure()
    _add_milestones(fig, tok, sub["date_dt"].min(), sub["date_dt"].max())

    fig.add_trace(
        go.Scatter(
            x=sub["date_dt"],
            y=sub["juro_real"],
            name="Juro Real ex-post (%)",
            mode="lines",
            line=dict(width=1.4, color=tok["emerald"], dash="dot"),
            fill="tozeroy",
            fillcolor="rgba(21, 128, 61, 0.10)" if theme_name == "light" else "rgba(52, 211, 153, 0.12)",
            hovertemplate="<b>%{x|%b/%Y}</b><br>Juro Real: %{y:.2f}% a.a.<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=sub["date_dt"],
            y=sub["ipca_12m"],
            name="IPCA 12 meses (%)",
            mode="lines",
            line=dict(width=2.2, color=tok["accent"]),
            hovertemplate="<b>%{x|%b/%Y}</b><br>IPCA 12m: %{y:.2f}%<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=sub["date_dt"],
            y=sub["selic"],
            name="Taxa Selic (%)",
            mode="lines",
            line=dict(width=2.8, color=tok["primary"]),
            hovertemplate="<b>%{x|%b/%Y}</b><br>Selic: %{y:.2f}% a.a.<extra></extra>",
        )
    )

    y_vals = pd.concat([sub["selic"], sub["ipca_12m"], sub["juro_real"]]).dropna()
    y_max = float(y_vals.max()) * 1.18 if not y_vals.empty else 16.0
    y_min = min(-1.0, float(y_vals.min()) - 1.0) if not y_vals.empty else -1.0

    fig.add_hline(y=0, line_width=1, line_color=tok["zero_line"], opacity=0.6)
    fig.update_xaxes(showgrid=False, tickformat="%Y", title=dict(text=""))
    fig.update_yaxes(
        showgrid=True,
        gridcolor=tok["grid"],
        range=[y_min, y_max],
        ticksuffix="%",
        title=dict(text="Taxa anual (%)", font=dict(size=11, color=tok["muted"])),
    )
    fig.update_layout(hovermode="x unified")
    _apply_base_layout(fig, theme_name, height=400, margin=dict(l=50, r=16, t=34, b=72))
    fig.update_layout(
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(family="Geist, sans-serif", color=tok["muted"], size=11),
        )
    )
    return fig


def build_macro_labor_chart(
    macro_df: pd.DataFrame,
    year_range: list[int],
    overlay_metric: str = "ibc_br",
    theme_name: str = "light",
) -> go.Figure:
    """Vis 2: Desocupação Brasil vs. Rendimento Real com opção de sobrepor IBC-Br ou Dólar."""
    tok = _theme(theme_name)
    sub = macro_df[(macro_df["year"] >= year_range[0]) & (macro_df["year"] <= year_range[1])].copy()
    if sub.dropna(subset=["desocupacao_br", "rendimento_br"], how="all").empty:
        return _empty_figure("Sem séries de trabalho e renda para o período.", theme_name)

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    fig.add_trace(
        go.Scatter(
            x=sub["date_dt"],
            y=sub["desocupacao_br"],
            name="Desocupação (%)",
            mode="lines",
            line=dict(width=2.6, color=tok["accent"]),
            hovertemplate="<b>%{x|%b/%Y}</b><br>Desocupação: %{y:.1f}%<extra></extra>",
        ),
        secondary_y=False,
    )

    fig.add_trace(
        go.Scatter(
            x=sub["date_dt"],
            y=sub["rendimento_br"],
            name="Renda Real (R$)",
            mode="lines",
            line=dict(width=2.6, color=tok["primary"]),
            hovertemplate="<b>%{x|%b/%Y}</b><br>Renda Real: R$ %{y:,.0f}<extra></extra>",
        ),
        secondary_y=True,
    )

    left_max_candidates = [float(sub["desocupacao_br"].max())]
    if overlay_metric == "dolar" and sub["dolar"].notna().any():
        fig.add_trace(
            go.Scatter(
                x=sub["date_dt"],
                y=sub["dolar"],
                name="Dólar (R$)",
                mode="lines",
                line=dict(width=1.8, color=tok["secondary_line"], dash="dash"),
                hovertemplate="<b>%{x|%b/%Y}</b><br>Dólar: R$ %{y:.2f}<extra></extra>",
            ),
            secondary_y=False,
        )
        left_max_candidates.append(float(sub["dolar"].max()))
    elif overlay_metric == "ibc_br" and sub["ibc_br"].notna().any():
        base = sub["ibc_br"].dropna().iloc[0]
        ibc_scaled = (sub["ibc_br"] / base) * 10.0
        fig.add_trace(
            go.Scatter(
                x=sub["date_dt"],
                y=ibc_scaled,
                name="IBC-Br (base 10)",
                customdata=sub["ibc_br"],
                mode="lines",
                line=dict(width=1.8, color=tok["emerald"], dash="dash"),
                hovertemplate="<b>%{x|%b/%Y}</b><br>IBC-Br: %{customdata:.1f} pts<extra></extra>",
            ),
            secondary_y=False,
        )
        left_max_candidates.append(float(ibc_scaled.max()))

    inc_valid = sub["rendimento_br"].dropna()
    if not inc_valid.empty:
        raw_min = float(inc_valid.min()) * 0.94
        raw_max = float(inc_valid.max()) * 1.10
        inc_min = float(int(raw_min // 500) * 500)
        inc_max = float((int(raw_max // 500) + 1) * 500)
    else:
        inc_min, inc_max = 2500.0, 4500.0
    left_max = max(left_max_candidates) * 1.15

    fig.update_xaxes(showgrid=False, tickformat="%Y")
    fig.update_yaxes(
        title=dict(text="Desocupação (%)", font=dict(size=11, color=tok["accent"])),
        showgrid=True,
        gridcolor=tok["grid"],
        range=[0, left_max],
        nticks=5,
        secondary_y=False,
    )
    fig.update_yaxes(
        title=dict(text="Renda Real (R$)", font=dict(size=11, color=tok["primary"])),
        showgrid=False,
        range=[inc_min, inc_max],
        dtick=500,
        tickprefix="R$ ",
        tickformat=",.0f",
        secondary_y=True,
    )
    fig.update_layout(hovermode="x unified")
    _apply_base_layout(fig, theme_name, height=400, margin=dict(l=48, r=58, t=20, b=72))
    fig.update_layout(
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(family="Geist, sans-serif", color=tok["muted"], size=11),
        )
    )
    return fig


def build_brazil_choropleth(
    uf_df: pd.DataFrame,
    geojson: dict,
    periodo: str,
    metric: str = "desocupacao",
    selected_uf: str = "CE",
    regions: list[str] | None = None,
    theme_name: str = "light",
) -> go.Figure:
    """Vis 3: Mapa coroplético oficial dos 27 estados (sem tiles externos, clicável)."""
    tok = _theme(theme_name)
    meta = UF_METRIC_META[metric]
    snap = uf_df[uf_df["periodo"] == periodo].copy()
    if snap.empty or not geojson.get("features"):
        return _empty_figure("Mapa indisponível para o trimestre selecionado.", theme_name, height=420)

    clean_geojson = _rewind_geojson_for_plotly(geojson)
    snap["uf_id"] = snap["uf_id"].astype(str)
    snap["in_region"] = True if not regions else snap["regiao_nome"].isin(regions)

    active_snap = snap[snap["in_region"] & snap[metric].notna()].copy()
    muted_snap = snap[~snap["in_region"] | snap[metric].isna()].copy()

    if active_snap.empty:
        active_snap = snap.dropna(subset=[metric]).copy()
        muted_snap = snap[snap[metric].isna()].copy()

    zmin = float(active_snap[metric].min()) if not active_snap.empty else 0.0
    zmax = float(active_snap[metric].max()) if not active_snap.empty else 1.0
    if zmin == zmax:
        zmax = zmin + 1.0

    unit_prefix = "R$ " if meta["unit"] == "R$" else ""
    unit_suffix = "%" if meta["unit"] == "%" else ""
    val_fmt = ",.0f" if meta["unit"] == "R$" else ".1f"

    fig = go.Figure()

    if not muted_snap.empty:
        fig.add_trace(
            go.Choropleth(
                geojson=clean_geojson,
                locations=muted_snap["uf_id"],
                featureidkey="properties.codarea",
                z=[0] * len(muted_snap),
                colorscale=[[0, tok["grid"]], [1, tok["grid"]]],
                showscale=False,
                marker_line_color=tok["geo_border"],
                marker_line_width=1.0,
                customdata=muted_snap[["uf_sigla", "uf_nome", "regiao_nome"]].values,
                hovertemplate="<b>%{customdata[1]} (%{customdata[0]})</b><br>Região: %{customdata[2]}<br>Fora do filtro regional ativo<extra></extra>",
                name="Fora do filtro",
            )
        )

    fig.add_trace(
        go.Choropleth(
            geojson=clean_geojson,
            locations=active_snap["uf_id"],
            featureidkey="properties.codarea",
            z=active_snap[metric],
            zmin=zmin,
            zmax=zmax,
            colorscale=str(meta["colorscale"]),
            reversescale=bool(meta["reverse_scale"]),
            marker_line_color=tok["geo_border"],
            marker_line_width=1.1,
            colorbar=dict(
                title=dict(text=str(meta["short"]), font=dict(size=11, color=tok["muted"])),
                thickness=10,
                len=0.72,
                tickprefix=unit_prefix,
                ticksuffix=unit_suffix,
                tickfont=dict(family="Geist Mono, monospace", size=10, color=tok["muted"]),
            ),
            customdata=active_snap[
                ["uf_sigla", "uf_nome", "regiao_nome", "desocupacao", "rendimento_real", "informalidade"]
            ].fillna(0).values,
            hovertemplate=(
                "<b>%{customdata[1]} (%{customdata[0]})</b> · %{customdata[2]}<br>"
                f"{meta['short']}: <b>{unit_prefix}%{{z:{val_fmt}}}{unit_suffix}</b><br>"
                "Desocupação: %{customdata[3]:.1f}% · Renda: R$ %{customdata[4]:,.0f}<br>"
                "Informalidade: %{customdata[5]:.1f}%<br>"
                "Clique para fixar análise do estado<extra></extra>"
            ),
            name="Estados",
        )
    )

    sel_row = snap[snap["uf_sigla"] == selected_uf]
    if not sel_row.empty and pd.notna(sel_row.iloc[0][metric]):
        fig.add_trace(
            go.Choropleth(
                geojson=clean_geojson,
                locations=sel_row["uf_id"],
                featureidkey="properties.codarea",
                z=sel_row[metric],
                zmin=zmin,
                zmax=zmax,
                colorscale=str(meta["colorscale"]),
                reversescale=bool(meta["reverse_scale"]),
                showscale=False,
                marker_line_color=tok["text"],
                marker_line_width=2.4,
                hoverinfo="skip",
                name=f"Selecionado ({selected_uf})",
            )
        )

    fig.update_geos(
        fitbounds="locations",
        visible=False,
        bgcolor="rgba(0,0,0,0)",
    )
    fig.update_layout(clickmode="event+select")
    return _apply_base_layout(fig, theme_name, height=420, margin=dict(l=4, r=8, t=12, b=4))


def build_uf_ranking_chart(
    uf_df: pd.DataFrame,
    periodo: str,
    metric: str = "desocupacao",
    selected_uf: str = "CE",
    regions: list[str] | None = None,
    theme_name: str = "light",
) -> go.Figure:
    """Vis 4: Ranking estadual horizontal colorido por região com linha da média nacional."""
    tok = _theme(theme_name)
    meta = UF_METRIC_META[metric]
    snap_all = uf_df[uf_df["periodo"] == periodo].dropna(subset=[metric]).copy()
    if snap_all.empty:
        return _empty_figure("Sem dados estaduais para o trimestre.", theme_name, height=540)

    nat_avg = float(snap_all[metric].mean())
    snap = snap_all.copy()
    if regions:
        filtered = snap[snap["regiao_nome"].isin(regions)]
        if not filtered.empty:
            snap = filtered

    snap = snap.sort_values(metric, ascending=True)
    colors = [REGION_COLORS.get(str(r), tok["primary"]) for r in snap["regiao_nome"]]
    line_widths = [1.8 if s == selected_uf else 0.0 for s in snap["uf_sigla"]]
    line_colors = [tok["text"] if s == selected_uf else "rgba(0,0,0,0)" for s in snap["uf_sigla"]]
    opacities = [1.0 if s == selected_uf else 0.65 for s in snap["uf_sigla"]]

    unit_prefix = "R$ " if meta["unit"] == "R$" else ""
    unit_suffix = "%" if meta["unit"] == "%" else ""
    val_fmt = ",.0f" if meta["unit"] == "R$" else ".1f"

    fig = go.Figure(
        go.Bar(
            x=snap[metric],
            y=snap["uf_sigla"],
            orientation="h",
            marker=dict(
                color=colors,
                opacity=opacities,
                line=dict(color=line_colors, width=line_widths),
            ),
            customdata=snap[["uf_nome", "regiao_nome"]].values,
            text=[f"{unit_prefix}{v:{val_fmt}}{unit_suffix}" for v in snap[metric]],
            textposition="outside",
            textfont=dict(family="Geist Mono, monospace", size=10, color=tok["muted"]),
            hovertemplate=(
                "<b>%{customdata[0]} (%{y})</b> · %{customdata[1]}<br>"
                f"{meta['short']}: <b>{unit_prefix}%{{x:{val_fmt}}}{unit_suffix}</b><extra></extra>"
            ),
            showlegend=False,
        )
    )

    fig.add_vline(
        x=nat_avg,
        line_dash="dot",
        line_width=1.2,
        line_color=tok["muted"],
        opacity=0.42,
        layer="below",
    )
    fig.add_annotation(
        x=nat_avg,
        xref="x",
        y=1.02,
        yref="paper",
        yanchor="bottom",
        xanchor="center",
        text=f"Média UF: {unit_prefix}{nat_avg:{val_fmt}}{unit_suffix}",
        showarrow=False,
        font=dict(family="Geist Mono, monospace", size=10, color=tok["text"]),
    )

    max_val = float(snap[metric].max())
    fig.update_xaxes(
        showgrid=True,
        gridcolor=tok["grid"],
        range=[0, max_val * 1.22],
        tickprefix=unit_prefix,
        ticksuffix=unit_suffix,
        title=dict(text=str(meta["label"]), font=dict(size=11, color=tok["muted"])),
    )
    fig.update_yaxes(
        showgrid=False,
        tickfont=dict(family="Geist Mono, monospace", size=11, color=tok["muted"]),
        title=dict(text=""),
    )
    return _apply_base_layout(fig, theme_name, height=540, margin=dict(l=38, r=54, t=34, b=38))


def build_animated_bubble_chart(
    uf_df: pd.DataFrame,
    year_range: list[int],
    regions: list[str] | None = None,
    theme_name: str = "light",
) -> go.Figure:
    """Vis 5: Animação estilo Gapminder — Desocupação × Renda Real × População Ocupada (2015–2026)."""
    tok = _theme(theme_name)
    sub = uf_df[(uf_df["year"] >= year_range[0]) & (uf_df["year"] <= year_range[1])].copy()
    if regions:
        sub_reg = sub[sub["regiao_nome"].isin(regions)]
        if not sub_reg.empty:
            sub = sub_reg

    sub = sub.dropna(subset=["desocupacao", "rendimento_real", "ocupados_mil"]).sort_values(
        ["periodo", "regiao_nome", "uf_sigla"]
    )
    if sub.empty:
        return _empty_figure("Dados insuficientes para gerar a animação temporal.", theme_name, height=460)

    x_min = max(0.0, float(sub["desocupacao"].min()) - 1.6)
    x_max = float(sub["desocupacao"].max()) + 2.0
    y_min = max(0.0, float(sub["rendimento_real"].min()) * 0.84)
    y_max = float(sub["rendimento_real"].max()) * 1.14

    sub["regiao_str"] = sub["regiao_nome"].astype(str)
    fig = px.scatter(
        sub,
        x="desocupacao",
        y="rendimento_real",
        size="ocupados_mil",
        color="regiao_str",
        text="uf_sigla",
        animation_frame="periodo_label",
        animation_group="uf_sigla",
        color_discrete_map=REGION_COLORS,
        category_orders={"regiao_str": list(REGION_COLORS.keys())},
        size_max=36,
        range_x=[x_min, x_max],
        range_y=[y_min, y_max],
        hover_name="uf_nome",
        hover_data={
            "uf_sigla": False,
            "regiao_str": True,
            "periodo_label": True,
            "desocupacao": ":.1f",
            "rendimento_real": ":,.0f",
            "ocupados_mil": ":,.0f",
        },
        labels={
            "desocupacao": "Taxa de Desocupação (%)",
            "rendimento_real": "Rendimento Médio Real (R$)",
            "ocupados_mil": "Ocupados (mil)",
            "regiao_str": "Região",
            "periodo_label": "Trimestre",
        },
    )

    pos_cycle = ["top center", "bottom center", "middle right", "middle left", "top right", "bottom left"]
    uf_pos_map = {
        uf: pos_cycle[i % len(pos_cycle)]
        for i, uf in enumerate(sorted(sub["uf_sigla"].unique()))
    }

    fig.update_traces(
        textposition="top center",
        textfont=dict(family="Geist Mono, monospace", size=9, color=tok["text"]),
        marker=dict(opacity=0.84, line=dict(width=1, color=tok["geo_border"])),
    )
    for tr in fig.data:
        if getattr(tr, "text", None) is not None:
            tr.textposition = [uf_pos_map.get(str(t), "top center") for t in tr.text]
    for frame in fig.frames:
        for tr in frame.data:
            t_vals = getattr(tr, "text", None)
            t_pos = [uf_pos_map.get(str(t), "top center") for t in t_vals] if t_vals is not None else "top center"
            tr.update(
                textposition=t_pos,
                textfont=dict(family="Geist Mono, monospace", size=9, color=tok["text"]),
            )

    fig.update_xaxes(showgrid=True, gridcolor=tok["grid"], ticksuffix="%")
    fig.update_yaxes(showgrid=True, gridcolor=tok["grid"], tickprefix="R$ ", tickformat=",.0f")
    fig.update_layout(legend_title_text="")

    if fig.layout.updatemenus:
        try:
            fig.layout.updatemenus[0].buttons[0].args[1]["frame"]["duration"] = 420
            fig.layout.updatemenus[0].buttons[0].args[1]["transition"]["duration"] = 220
            fig.layout.updatemenus[0].font = dict(color=tok["text"], size=11)
        except (IndexError, KeyError, TypeError):
            pass
    if fig.layout.sliders:
        try:
            # Oculta os 47 rótulos sobrepostos na régua mantendo o contador currentvalue legível
            fig.layout.sliders[0].font = dict(color="rgba(0,0,0,0)", size=1)
            fig.layout.sliders[0].ticklen = 0
            fig.layout.sliders[0].currentvalue = dict(
                prefix="Trimestre: ",
                font=dict(family="Geist Mono, monospace", color=tok["text"], size=12),
            )
        except (IndexError, KeyError, TypeError):
            pass

    return _apply_base_layout(fig, theme_name, height=460, margin=dict(l=60, r=20, t=44, b=44))


def build_uf_comparison_chart(
    uf_df: pd.DataFrame,
    selected_ufs: list[str],
    metric: str = "desocupacao",
    year_range: list[int] | None = None,
    highlight_uf: str | None = None,
    theme_name: str = "light",
) -> go.Figure:
    """Vis 6: Comparador multi-estado ao longo do tempo com média Brasil como referência."""
    tok = _theme(theme_name)
    meta = UF_METRIC_META[metric]
    sub = uf_df.copy()
    if year_range and len(year_range) == 2:
        sub = sub[(sub["year"] >= year_range[0]) & (sub["year"] <= year_range[1])]

    if sub.empty:
        return _empty_figure("Sem séries para o comparador.", theme_name, height=420)

    nat = sub.groupby(["periodo", "periodo_label"], as_index=False)[metric].mean().sort_values("periodo")
    unit_prefix = "R$ " if meta["unit"] == "R$" else ""
    unit_suffix = "%" if meta["unit"] == "%" else ""
    val_fmt = ",.0f" if meta["unit"] == "R$" else ".1f"

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=nat["periodo_label"],
            y=nat[metric],
            name="Média UFs",
            mode="lines",
            line=dict(width=1.8, color=tok["muted"], dash="dash"),
            hovertemplate=f"<b>%{{x}}</b><br>Média UFs: {unit_prefix}%{{y:{val_fmt}}}{unit_suffix}<extra></extra>",
        )
    )

    palette = [
        tok["primary"],
        tok["accent"],
        tok["emerald"],
        tok["amber"],
        "#9333EA",
        tok["secondary_line"],
        "#0284C7",
    ]
    ufs_to_plot = list(dict.fromkeys([u for u in (selected_ufs or []) if u]))[:7]

    for idx, uf_sigla in enumerate(ufs_to_plot):
        uf_sub = sub[sub["uf_sigla"] == uf_sigla].dropna(subset=[metric]).sort_values("periodo")
        if uf_sub.empty:
            continue
        uf_name = uf_sub.iloc[0]["uf_nome"]
        is_hl = uf_sigla == highlight_uf
        color = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=uf_sub["periodo_label"],
                y=uf_sub[metric],
                name=uf_sigla,
                mode="lines+markers" if is_hl else "lines",
                opacity=1.0 if is_hl else 0.72,
                line=dict(width=2.8 if is_hl else 1.8, color=color),
                marker=dict(size=5) if is_hl else None,
                hovertemplate=(
                    f"<b>{uf_name} ({uf_sigla})</b> · %{{x}}<br>"
                    f"{meta['short']}: <b>{unit_prefix}%{{y:{val_fmt}}}{unit_suffix}</b><extra></extra>"
                ),
            )
        )

    fig.update_xaxes(showgrid=False, nticks=7, title=dict(text=""))
    fig.update_yaxes(
        showgrid=True,
        gridcolor=tok["grid"],
        tickprefix=unit_prefix,
        ticksuffix=unit_suffix,
        title=dict(text=str(meta["label"]), font=dict(size=11, color=tok["muted"])),
    )
    fig.update_layout(hovermode="x unified")
    _apply_base_layout(fig, theme_name, height=400, margin=dict(l=54, r=16, t=16, b=72))
    fig.update_layout(
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="left",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(family="Geist Mono, monospace", color=tok["muted"], size=11),
        )
    )
    return fig


def build_sector_chart(
    sector_df: pd.DataFrame,
    periodo: str,
    localidade_id: str = "N1-1",
    theme_name: str = "light",
) -> go.Figure:
    """Vis 7: Quadrantes setoriais — Empregos Gerados (milhões) × Rendimento Médio Real (R$)."""
    tok = _theme(theme_name)
    sub = sector_df[
        (sector_df["periodo"] == periodo) & (sector_df["localidade_id"] == localidade_id)
    ].dropna(subset=["ocupados_mil", "rendimento_real"]).copy()

    if sub.empty:
        return _empty_figure("Sem dados setoriais para o recorte.", theme_name, height=440)

    sub["massa_salarial_bi"] = (sub["ocupados_mil"] * 1000.0 * sub["rendimento_real"]) / 1e9
    sub["setor_curto"] = sub["setor_id"].astype(str).map(SECTOR_SHORT_LABELS).fillna(sub["setor_nome"])

    med_emp = float(sub["ocupados_mi"].median())
    med_inc = float(sub["rendimento_real"].median())

    # Posicionamento por setor para evitar colisão entre clusters próximos e linhas de mediana
    pos_map = {
        "47947": "bottom center",  # Agropecuária
        "56623": "top center",     # Aloj. & Alim.
        "47949": "top right",      # Construção
        "56627": "bottom left",    # Outros Serv.
        "56622": "top left",       # Transporte
        "47948": "top center",     # Indústria
        "47950": "top left",       # Comércio
        "60032": "bottom left",    # Adm. Púb./Saúde/Ed.
        "56624": "bottom center",  # TI & Finanças
        "56628": "top right",      # Domésticos
    }
    text_positions = [pos_map.get(str(sid), "top center") for sid in sub["setor_id"]]

    fig = px.scatter(
        sub,
        x="ocupados_mi",
        y="rendimento_real",
        size="massa_salarial_bi",
        color="rendimento_real",
        text="setor_curto",
        color_continuous_scale="Tealgrn",
        size_max=40,
        hover_name="setor_nome",
        custom_data=["ocupados_mi", "rendimento_real", "massa_salarial_bi"],
        labels={
            "ocupados_mi": "Pessoas Ocupadas (milhões)",
            "rendimento_real": "Rendimento Médio Real (R$)",
        },
    )

    fig.update_traces(
        textposition=text_positions,
        textfont=dict(family="Geist, sans-serif", size=10, color=tok["text"]),
        marker=dict(opacity=0.88, line=dict(width=1.2, color=tok["geo_border"])),
        hovertemplate=(
            "<b>%{hovertext}</b><br>"
            "Ocupados: <b>%{customdata[0]:.2f} mi</b><br>"
            "Rendimento Médio: <b>R$ %{customdata[1]:,.0f}</b><br>"
            "Massa de Rendimentos: <b>R$ %{customdata[2]:.1f} bi/mês</b><extra></extra>"
        ),
    )

    fig.add_vline(x=med_emp, line_dash="dot", line_color=tok["muted"], opacity=0.55)
    fig.add_hline(y=med_inc, line_dash="dot", line_color=tok["muted"], opacity=0.55)

    x_max = float(sub["ocupados_mi"].max()) * 1.24
    y_min = max(0.0, float(sub["rendimento_real"].min()) * 0.72)
    y_max = float(sub["rendimento_real"].max()) * 1.18

    fig.update_xaxes(showgrid=True, gridcolor=tok["grid"], range=[-0.8, x_max], ticksuffix=" mi")
    fig.update_yaxes(showgrid=True, gridcolor=tok["grid"], range=[y_min, y_max], tickprefix="R$ ", tickformat=",.0f")
    fig.update_coloraxes(showscale=False)
    return _apply_base_layout(fig, theme_name, height=440, margin=dict(l=60, r=20, t=16, b=44))
