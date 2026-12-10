"""Callbacks interativos do dashboard Pulso Econômico Brasil."""

from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import Input, Output, State, ctx, html, no_update
from dash.dcc import send_data_frame

from src.charts import (
    build_animated_bubble_chart,
    build_brazil_choropleth,
    build_macro_labor_chart,
    build_macro_policy_chart,
    build_sector_chart,
    build_uf_comparison_chart,
    build_uf_ranking_chart,
)
from src.config import DEFAULT_SELECTED_UF, UF_METRIC_META
from src.data_service import (
    build_geo_insight,
    build_macro_insight,
    build_sector_insight,
    compute_macro_kpis,
    format_brl,
    format_pct,
    format_quarter_label,
    load_data_bundle,
    sync_all_sources,
)


def _render_kpi_cards(kpis: list[dict]) -> html.Div:
    cards = []
    for kpi in kpis:
        delta_cls = "kpi-delta mono-num kpi-delta-neutral"
        prefix = ""
        if kpi["delta_good"] is True:
            delta_cls = "kpi-delta mono-num kpi-delta-good"
            prefix = "▲ " if str(kpi["delta"]).startswith("+") else "▼ "
        elif kpi["delta_good"] is False:
            delta_cls = "kpi-delta mono-num kpi-delta-warn"
            prefix = "▲ " if str(kpi["delta"]).startswith("+") else "▼ "

        cards.append(
            html.Div(
                className="kpi-card",
                children=[
                    html.Div(kpi["title"], className="kpi-title"),
                    html.Div(kpi["value"], className="kpi-value mono-num"),
                    html.Div(f"{prefix}{kpi['delta']}", className=delta_cls),
                    html.Div(kpi["ref"], className="kpi-ref mono-num"),
                ],
            )
        )
    return html.Div(cards, className="kpi-grid")


def _render_uf_xray(uf_df, periodo: str, selected_uf: str, metric: str) -> list:
    snap = uf_df[uf_df["periodo"] == periodo].copy()
    row_df = snap[snap["uf_sigla"] == selected_uf]
    if row_df.empty:
        return [html.Div("Clique em um estado no mapa para inspecionar os indicadores", className="uf-xray-meta")]

    row = row_df.iloc[0]
    ranked = snap.dropna(subset=[metric]).sort_values(
        metric,
        ascending=not bool(UF_METRIC_META[metric]["higher_is_better"]),
    )
    rank_pos = None
    if selected_uf in ranked["uf_sigla"].values:
        rank_pos = int(ranked["uf_sigla"].tolist().index(selected_uf) + 1)

    rank_badge = f"#{rank_pos} de {len(ranked)} UFs" if rank_pos else "Sem ranking"
    ocupados_txt = f"{row['ocupados_mil']:,.0f} mil".replace(",", ".") if row["ocupados_mil"] == row["ocupados_mil"] else "—"

    return [
        html.Div(
            className="d-flex justify-content-between align-items-center flex-wrap gap-2",
            children=[
                html.Div(
                    [
                        html.Span(f"{row['uf_nome']} ({row['uf_sigla']})", className="uf-xray-title"),
                        html.Span(
                            f" · {row['regiao_nome']} · {format_quarter_label(periodo)}",
                            className="uf-xray-meta mono-num",
                        ),
                    ]
                ),
                html.Span(rank_badge, className="uf-xray-rank mono-num"),
            ],
        ),
        html.Div(
            className="uf-xray-grid",
            children=[
                html.Div(
                    className="uf-xray-stat",
                    children=[
                        html.Div("Desocupação", className="uf-xray-stat-label"),
                        html.Div(format_pct(row["desocupacao"], 1), className="uf-xray-stat-val mono-num"),
                    ],
                ),
                html.Div(
                    className="uf-xray-stat",
                    children=[
                        html.Div("Renda Real", className="uf-xray-stat-label"),
                        html.Div(format_brl(row["rendimento_real"], 0), className="uf-xray-stat-val mono-num"),
                    ],
                ),
                html.Div(
                    className="uf-xray-stat",
                    children=[
                        html.Div("Informalidade", className="uf-xray-stat-label"),
                        html.Div(format_pct(row["informalidade"], 1), className="uf-xray-stat-val mono-num"),
                    ],
                ),
                html.Div(
                    className="uf-xray-stat",
                    children=[
                        html.Div("Ocupados", className="uf-xray-stat-label"),
                        html.Div(ocupados_txt, className="uf-xray-stat-val mono-num"),
                    ],
                ),
            ],
        ),
    ]


def register_callbacks(app) -> None:
    """Registra todos os callbacks na instância Dash."""

    @app.callback(
        Output("theme-store", "data"),
        Output("app-shell", "className"),
        Output("btn-theme-toggle", "children"),
        Input("btn-theme-toggle", "n_clicks"),
        State("theme-store", "data"),
        prevent_initial_call=True,
    )
    def toggle_theme(n_clicks: int, current_theme: str):
        _ = n_clicks
        next_theme = "dark" if current_theme == "light" else "light"
        shell_cls = "app-shell theme-dark" if next_theme == "dark" else "app-shell"
        btn_label = "Modo claro" if next_theme == "dark" else "Modo escuro"
        return next_theme, shell_cls, btn_label

    @app.callback(
        Output("sync-version", "data"),
        Output("sync-feedback", "children"),
        Output("db-status-badge", "children"),
        Output("filter-quarter", "options"),
        Input("btn-sync-live", "n_clicks"),
        State("sync-version", "data"),
        prevent_initial_call=True,
    )
    def handle_live_sync(n_clicks: int, current_version: int):
        if not n_clicks:
            return no_update, no_update, no_update, no_update
        summary = sync_all_sources(force_seed_path=False)
        next_version = (current_version or 0) + 1

        step_results = summary.get("step_results", {})
        errors = [k for k, v in step_results.items() if v.get("status") != "ok"]
        if not errors:
            alert = dbc.Alert(
                "APIs do IBGE e Banco Central sincronizadas no SQLite.",
                color="success",
                dismissable=True,
                duration=5000,
                className="sync-alert",
            )
        else:
            alert = dbc.Alert(
                f"Sincronização parcial ({len(errors)} fonte(s) em cache local).",
                color="warning",
                dismissable=True,
                duration=6000,
                className="sync-alert",
            )

        last_dates = [s["last_sync"] for s in summary.get("sync", []) if s.get("status") == "ok"]
        last_sync_label = max(last_dates) if last_dates else "Atualizado agora"
        badge_text = (
            f"SQLite {summary['size_kb']} KiB · "
            f"Sincronizado em {last_sync_label}"
        )

        bundle = load_data_bundle(version=next_version)
        periods = sorted(bundle["uf_quarterly"]["periodo"].unique().tolist(), reverse=True)
        q_options = [{"label": format_quarter_label(p), "value": p} for p in periods]
        return next_version, alert, badge_text, q_options

    @app.callback(
        Output("selected-uf-store", "data"),
        Input("graph-brazil-map", "clickData"),
        Input("btn-reset-uf", "n_clicks"),
        State("selected-uf-store", "data"),
        State("sync-version", "data"),
        prevent_initial_call=True,
    )
    def update_selected_uf(click_data, reset_clicks, current_uf: str, sync_version: int):
        _ = reset_clicks
        trigger = ctx.triggered_id
        if trigger == "btn-reset-uf":
            return DEFAULT_SELECTED_UF

        if trigger == "graph-brazil-map" and click_data and click_data.get("points"):
            pt = click_data["points"][0]
            custom = pt.get("customdata")
            if isinstance(custom, (list, tuple)) and custom:
                return str(custom[0])
            loc_id = str(pt.get("location", ""))
            bundle = load_data_bundle(version=sync_version or 0)
            ufs_df = bundle["ufs"]
            match = ufs_df[ufs_df["uf_id"].astype(str) == loc_id]
            if not match.empty:
                return str(match.iloc[0]["sigla"])
        return current_uf or DEFAULT_SELECTED_UF

    @app.callback(
        Output("kpi-strip-container", "children"),
        Output("macro-insight-box", "children"),
        Output("graph-macro-policy", "figure"),
        Output("graph-macro-labor", "figure"),
        Input("filter-year-range", "value"),
        Input("macro-labor-overlay", "value"),
        Input("theme-store", "data"),
        Input("sync-version", "data"),
    )
    def update_macro_section(year_range: list[int], overlay: str, theme: str, sync_version: int):
        bundle = load_data_bundle(version=sync_version or 0)
        macro_df = bundle["macro"]
        uf_df = bundle["uf_quarterly"]
        years = year_range or [2015, 2026]

        kpis = compute_macro_kpis(macro_df, uf_df, years)
        insight = build_macro_insight(macro_df, years)
        fig_policy = build_macro_policy_chart(macro_df, years, theme_name=theme or "light")
        fig_labor = build_macro_labor_chart(macro_df, years, overlay_metric=overlay or "ibc_br", theme_name=theme or "light")
        return _render_kpi_cards(kpis), insight, fig_policy, fig_labor

    @app.callback(
        Output("geo-insight-box", "children"),
        Output("graph-brazil-map", "figure"),
        Output("graph-uf-ranking", "figure"),
        Output("selected-uf-card", "children"),
        Input("filter-quarter", "value"),
        Input("geo-metric-select", "value"),
        Input("filter-regions", "value"),
        Input("selected-uf-store", "data"),
        Input("theme-store", "data"),
        Input("sync-version", "data"),
    )
    def update_geo_section(
        periodo: str,
        metric: str,
        regions: list[str] | None,
        selected_uf: str,
        theme: str,
        sync_version: int,
    ):
        bundle = load_data_bundle(version=sync_version or 0)
        uf_df = bundle["uf_quarterly"]
        geojson = bundle["geojson"]
        target_period = periodo or (uf_df["periodo"].max() if not uf_df.empty else "202603")
        target_metric = metric or "desocupacao"
        target_uf = selected_uf or DEFAULT_SELECTED_UF
        theme_name = theme or "light"

        insight = build_geo_insight(uf_df, target_period, target_metric, regions, target_uf)
        fig_map = build_brazil_choropleth(
            uf_df, geojson, target_period, target_metric, target_uf, regions, theme_name=theme_name
        )
        fig_rank = build_uf_ranking_chart(
            uf_df, target_period, target_metric, target_uf, regions, theme_name=theme_name
        )
        xray_children = _render_uf_xray(uf_df, target_period, target_uf, target_metric)
        return insight, fig_map, fig_rank, xray_children

    @app.callback(
        Output("graph-animated-gapminder", "figure"),
        Input("filter-year-range", "value"),
        Input("filter-regions", "value"),
        Input("theme-store", "data"),
        Input("sync-version", "data"),
    )
    def update_gapminder_section(
        year_range: list[int],
        regions: list[str] | None,
        theme: str,
        sync_version: int,
    ):
        bundle = load_data_bundle(version=sync_version or 0)
        return build_animated_bubble_chart(
            bundle["uf_quarterly"],
            year_range or [2015, 2026],
            regions,
            theme_name=theme or "light",
        )

    @app.callback(
        Output("graph-uf-compare", "figure"),
        Input("compare-ufs-select", "value"),
        Input("compare-metric-select", "value"),
        Input("filter-year-range", "value"),
        Input("selected-uf-store", "data"),
        Input("theme-store", "data"),
        Input("sync-version", "data"),
    )
    def update_compare_section(
        selected_ufs: list[str] | None,
        metric: str,
        year_range: list[int],
        selected_uf: str,
        theme: str,
        sync_version: int,
    ):
        bundle = load_data_bundle(version=sync_version or 0)
        ufs_list = list(selected_ufs or [])
        if selected_uf and selected_uf not in ufs_list and len(ufs_list) < 7:
            ufs_list.append(selected_uf)
        return build_uf_comparison_chart(
            bundle["uf_quarterly"],
            ufs_list,
            metric=metric or "desocupacao",
            year_range=year_range or [2015, 2026],
            highlight_uf=selected_uf,
            theme_name=theme or "light",
        )

    @app.callback(
        Output("sector-insight-box", "children"),
        Output("graph-sector-quadrant", "figure"),
        Output("uf-data-table", "data"),
        Input("filter-quarter", "value"),
        Input("sector-loc-select", "value"),
        Input("filter-regions", "value"),
        Input("table-search-input", "value"),
        Input("theme-store", "data"),
        Input("sync-version", "data"),
    )
    def update_sector_and_table(
        periodo: str,
        loc_id: str,
        regions: list[str] | None,
        search_query: str | None,
        theme: str,
        sync_version: int,
    ):
        bundle = load_data_bundle(version=sync_version or 0)
        uf_df = bundle["uf_quarterly"]
        sector_df = bundle["sector"]
        target_period = periodo or (uf_df["periodo"].max() if not uf_df.empty else "202603")
        target_loc = loc_id or "N1-1"

        insight = build_sector_insight(sector_df, target_period, target_loc)
        fig_sector = build_sector_chart(sector_df, target_period, target_loc, theme_name=theme or "light")

        table_df = uf_df[uf_df["periodo"] == target_period].copy()
        if regions:
            table_df = table_df[table_df["regiao_nome"].isin(regions)]
        table_df["regiao_nome"] = table_df["regiao_nome"].astype(str)
        if search_query and search_query.strip():
            q = search_query.strip().lower()
            mask = (
                table_df["uf_sigla"].str.lower().str.contains(q, na=False)
                | table_df["uf_nome"].str.lower().str.contains(q, na=False)
                | table_df["regiao_nome"].str.lower().str.contains(q, na=False)
            )
            table_df = table_df[mask]
        table_df = table_df.sort_values("desocupacao", ascending=False)
        for col in ("desocupacao", "subutilizacao", "informalidade"):
            table_df[col] = table_df[col].round(1)
        for col in ("rendimento_real", "ocupados_mil"):
            table_df[col] = table_df[col].round(0)

        cols = [
            "uf_sigla",
            "uf_nome",
            "regiao_nome",
            "desocupacao",
            "rendimento_real",
            "informalidade",
            "subutilizacao",
            "ocupados_mil",
        ]
        records = table_df[cols].to_dict("records")
        return insight, fig_sector, records

    @app.callback(
        Output("download-uf-csv", "data"),
        Input("btn-export-csv", "n_clicks"),
        State("filter-year-range", "value"),
        State("filter-regions", "value"),
        State("sync-version", "data"),
        prevent_initial_call=True,
    )
    def export_filtered_csv(
        n_clicks: int,
        year_range: list[int] | None,
        regions: list[str] | None,
        sync_version: int,
    ):
        if not n_clicks:
            return no_update
        bundle = load_data_bundle(version=sync_version or 0)
        df = bundle["uf_quarterly"].copy()
        if year_range and len(year_range) == 2:
            df = df[(df["year"] >= year_range[0]) & (df["year"] <= year_range[1])]
        if regions:
            df = df[df["regiao_nome"].isin(regions)]

        export_cols = [
            "periodo",
            "periodo_label",
            "uf_sigla",
            "uf_nome",
            "regiao_nome",
            "desocupacao",
            "subutilizacao",
            "rendimento_real",
            "informalidade",
            "ocupados_mil",
        ]
        df["regiao_nome"] = df["regiao_nome"].astype(str)
        return send_data_frame(
            df[export_cols].to_csv,
            filename="pulso_economico_brasil_ufs.csv",
            index=False,
            encoding="utf-8-sig",
        )
