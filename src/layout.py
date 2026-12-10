"""Definição estrutural do layout em 4 atos de storytelling com dados."""

from __future__ import annotations

import dash_bootstrap_components as dbc
from dash import dash_table, dcc, html
from dash.dash_table.Format import Format, Group, Scheme

from src.config import (
    DEFAULT_COMPARE_UFS,
    DEFAULT_SELECTED_UF,
    END_YEAR,
    REGION_ORDER,
    START_YEAR,
    UF_METRIC_META,
)
from src.data_service import format_quarter_label, load_data_bundle
from src.database import get_db_summary


def _act_header(num: str, title: str, lead: str, section_id: str) -> html.Div:
    """Cabeçalho numerado editorial para cada seção analítica."""
    return html.Div(
        id=section_id,
        className="act-header",
        children=[
            html.Div(
                className="act-title-row",
                children=[
                    html.Span(num, className="act-num mono-num"),
                    html.H2(title, className="act-title"),
                ],
            ),
            html.P(lead, className="act-lead"),
        ],
    )


def build_layout() -> html.Div:
    """Constrói a árvore de componentes Dash lendo apenas opções iniciais do SQLite."""
    bundle = load_data_bundle()
    summary = get_db_summary()
    uf_df = bundle["uf_quarterly"]
    ufs_df = bundle["ufs"]
    sector_df = bundle["sector"]

    periods = sorted(uf_df["periodo"].unique().tolist(), reverse=True) if not uf_df.empty else ["202603"]
    latest_period = periods[0]
    quarter_options = [{"label": format_quarter_label(p), "value": p} for p in periods]

    region_options = [{"label": r, "value": r} for r in REGION_ORDER]
    uf_options = [
        {"label": f"{row['sigla']} — {row['nome']}", "value": row["sigla"]}
        for _, row in ufs_df.sort_values("sigla").iterrows()
    ]
    metric_options = [
        {"label": meta["short"], "value": key}
        for key, meta in UF_METRIC_META.items()
    ]

    if not sector_df.empty:
        locs = (
            sector_df[["localidade_id", "localidade_nome", "nivel"]]
            .drop_duplicates()
            .sort_values(["nivel", "localidade_id"])
        )
        sector_loc_options = [
            {
                "label": f"{r['localidade_nome']} ({'Nacional' if r['nivel'] == 'N1' else 'Região'})",
                "value": r["localidade_id"],
            }
            for _, r in locs.iterrows()
        ]
    else:
        sector_loc_options = [{"label": "Brasil (Nacional)", "value": "N1-1"}]

    last_sync_dates = [s["last_sync"] for s in summary.get("sync", []) if s.get("status") == "ok"]
    last_sync_label = max(last_sync_dates) if last_sync_dates else "Seed offline"

    year_marks = {y: str(y) for y in (2015, 2018, 2021, 2024, 2026) if START_YEAR <= y <= END_YEAR}

    pct_fmt = Format(precision=1, scheme=Scheme.fixed)
    int_fmt = Format(precision=0, scheme=Scheme.fixed, group=Group.yes)

    return html.Div(
        id="app-shell",
        className="app-shell",
        children=[
            dcc.Store(id="theme-store", data="light"),
            dcc.Store(id="sync-version", data=0),
            dcc.Store(id="selected-uf-store", data=DEFAULT_SELECTED_UF),
            dcc.Download(id="download-uf-csv"),
            # ==================== BARRA SUPERIOR ====================
            html.Header(
                className="topbar",
                children=[
                    html.Div(
                        className="app-container topbar-inner",
                        children=[
                            html.Div(
                                className="topbar-brand",
                                children=[
                                    html.Span(className="status-dot"),
                                    html.Span("Pulso Econômico Brasil", className="brand-name"),
                                    html.Span("2015–2026", className="brand-period mono-num"),
                                ],
                            ),
                            html.Nav(
                                className="topbar-nav",
                                children=[
                                    html.A("Macro", href="#sec-macro", className="nav-link-item"),
                                    html.A("Geografia", href="#sec-geo", className="nav-link-item"),
                                    html.A("Trajetórias", href="#sec-trajectories", className="nav-link-item"),
                                    html.A("Setores", href="#sec-sectors", className="nav-link-item"),
                                ],
                            ),
                            html.Div(
                                className="topbar-actions",
                                children=[
                                    html.Button(
                                        "Atualizar dados",
                                        id="btn-sync-live",
                                        type="button",
                                        className="ui-btn ui-btn-primary",
                                    ),
                                    html.Button(
                                        "Modo escuro",
                                        id="btn-theme-toggle",
                                        type="button",
                                        className="ui-btn ui-btn-secondary",
                                    ),
                                ],
                            ),
                        ],
                    )
                ],
            ),
            # ==================== CONTEÚDO PRINCIPAL ====================
            html.Main(
                className="app-container",
                children=[
                    # Intro executiva
                    html.Div(
                        className="page-intro",
                        children=[
                            html.Div(
                                className="page-intro-copy",
                                children=[
                                    html.H1("Economia, inflação e emprego no Brasil", className="hero-title"),
                                    html.P(
                                        "Séries oficiais do Banco Central e IBGE nos 27 estados brasileiros",
                                        className="hero-subtitle",
                                    ),
                                ],
                            ),
                            html.Div(
                                className="page-intro-meta",
                                children=[
                                    html.Span(
                                        id="db-status-badge",
                                        className="mono-num db-meta-text",
                                        children=(
                                            f"SQLite {summary['size_kb']} KiB · "
                                            f"Sincronizado em {last_sync_label}"
                                        ),
                                    ),
                                    dcc.Loading(
                                        id="loading-sync",
                                        type="dot",
                                        color="#0E5A7A",
                                        children=html.Div(id="sync-feedback", className="sync-feedback-wrap"),
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # KPI Strip (Grid de 5 colunas sem órfãos)
                    html.Div(id="kpi-strip-container", className="mb-4"),
                    # Barra Global de Filtros
                    html.Div(
                        className="filter-toolbar",
                        children=[
                            html.Div(
                                className="filter-grid",
                                children=[
                                    html.Div(
                                        className="filter-item filter-item-slider",
                                        children=[
                                            html.Label("Período", className="filter-label"),
                                            dcc.RangeSlider(
                                                id="filter-year-range",
                                                min=START_YEAR,
                                                max=END_YEAR,
                                                step=1,
                                                value=[START_YEAR, END_YEAR],
                                                marks=year_marks,
                                                allowCross=False,
                                                tooltip={"placement": "bottom", "always_visible": False},
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="filter-item",
                                        children=[
                                            html.Label("Regiões", className="filter-label"),
                                            dcc.Dropdown(
                                                id="filter-regions",
                                                options=region_options,
                                                value=[],
                                                multi=True,
                                                placeholder="Todas as regiões",
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="filter-item",
                                        children=[
                                            html.Label("Trimestre de referência", className="filter-label"),
                                            dcc.Dropdown(
                                                id="filter-quarter",
                                                options=quarter_options,
                                                value=latest_period,
                                                clearable=False,
                                            ),
                                        ],
                                    ),
                                    html.Div(
                                        className="filter-item filter-item-action",
                                        children=[
                                            html.Button(
                                                "Exportar CSV",
                                                id="btn-export-csv",
                                                type="button",
                                                className="ui-btn ui-btn-secondary",
                                            ),
                                        ],
                                    ),
                                ],
                            )
                        ],
                    ),
                    # ==================== ATO 1: MACROECONOMIA ====================
                    html.Section(
                        className="story-act",
                        children=[
                            _act_header(
                                "01",
                                "Pulso macroeconômico",
                                "Quando o IPCA acelera, a Selic sobe e o juro real encarece o crédito, moldando atividade e renda",
                                "sec-macro",
                            ),
                            html.Div(id="macro-insight-box", className="insight-callout"),
                            dbc.Row(
                                className="g-4",
                                children=[
                                    dbc.Col(
                                        lg=7,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Política monetária, inflação e juro real",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Selic anualizada, IPCA em 12 meses e juro real ex-post (Fisher)",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-macro-policy",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    dbc.Col(
                                        lg=5,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        className="card-header-split",
                                                        children=[
                                                            html.Div(
                                                                children=[
                                                                    html.Div(
                                                                        "Mercado de trabalho e atividade",
                                                                        className="chart-card-title",
                                                                    ),
                                                                    html.Div(
                                                                        "Desocupação nacional, renda real e série auxiliar",
                                                                        className="chart-card-subtitle mb-0",
                                                                    ),
                                                                ]
                                                            ),
                                                            dbc.RadioItems(
                                                                id="macro-labor-overlay",
                                                                options=[
                                                                    {"label": "IBC-Br", "value": "ibc_br"},
                                                                    {"label": "Dólar", "value": "dolar"},
                                                                    {"label": "Nenhum", "value": "none"},
                                                                ],
                                                                value="ibc_br",
                                                                inline=True,
                                                                inputClassName="btn-check",
                                                                labelClassName="btn",
                                                                labelCheckedClassName="active",
                                                                className="segmented-group",
                                                            ),
                                                        ],
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-macro-labor",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # ==================== ATO 2: GEOGRAFIA & CROSS-FILTERING ====================
                    html.Section(
                        className="story-act",
                        children=[
                            html.Div(
                                className="section-head-split",
                                children=[
                                    _act_header(
                                        "02",
                                        "Geografia do emprego, renda e informalidade",
                                        "Clique em qualquer estado no mapa para atualizar o Raio-X e destacá-lo no ranking",
                                        "sec-geo",
                                    ),
                                    dbc.RadioItems(
                                        id="geo-metric-select",
                                        options=metric_options,
                                        value="desocupacao",
                                        inline=True,
                                        inputClassName="btn-check",
                                        labelClassName="btn",
                                        labelCheckedClassName="active",
                                        className="segmented-group",
                                    ),
                                ],
                            ),
                            html.Div(id="geo-insight-box", className="insight-callout"),
                            dbc.Row(
                                className="g-4",
                                children=[
                                    dbc.Col(
                                        lg=7,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Distribuição territorial por UF",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Selecione um estado no mapa para inspecionar o trimestre",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-brazil-map",
                                                        config={"displayModeBar": False},
                                                    ),
                                                    html.Div(
                                                        className="d-flex justify-content-between align-items-center mt-2",
                                                        children=[
                                                            html.Span(
                                                                "Clique em um estado para fixar o Raio-X",
                                                                className="uf-xray-meta",
                                                            ),
                                                            html.Button(
                                                                "Focar no Ceará (CE)",
                                                                id="btn-reset-uf",
                                                                type="button",
                                                                className="ui-btn-link",
                                                            ),
                                                        ],
                                                    ),
                                                    html.Div(id="selected-uf-card", className="uf-xray-card"),
                                                ],
                                            )
                                        ],
                                    ),
                                    dbc.Col(
                                        lg=5,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Ranking estadual",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Comparação entre UFs frente à média nacional",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-uf-ranking",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # ==================== ATO 3: DINÂMICA TEMPORAL & COMPARADOR ====================
                    html.Section(
                        className="story-act",
                        children=[
                            _act_header(
                                "03",
                                "Trajetórias estruturais e comparação entre estados",
                                "Acompanhe trimestre a trimestre a migração entre desocupação e renda real ou compare curvas estaduais",
                                "sec-trajectories",
                            ),
                            dbc.Row(
                                className="g-4",
                                children=[
                                    dbc.Col(
                                        lg=7,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Trajetória dos 27 estados",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Desocupação, rendimento real e população ocupada por trimestre",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-animated-gapminder",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    dbc.Col(
                                        lg=5,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Comparador multi-estado",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Evolução de até 7 UFs frente à média nacional",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dbc.Row(
                                                        className="g-2 mb-3",
                                                        children=[
                                                            dbc.Col(
                                                                sm=7,
                                                                children=[
                                                                    html.Label("Estados comparados", className="filter-label"),
                                                                    dcc.Dropdown(
                                                                        id="compare-ufs-select",
                                                                        options=uf_options,
                                                                        value=DEFAULT_COMPARE_UFS,
                                                                        multi=True,
                                                                        placeholder="Selecionar estados",
                                                                    ),
                                                                ],
                                                            ),
                                                            dbc.Col(
                                                                sm=5,
                                                                children=[
                                                                    html.Label("Indicador", className="filter-label"),
                                                                    dcc.Dropdown(
                                                                        id="compare-metric-select",
                                                                        options=metric_options,
                                                                        value="desocupacao",
                                                                        clearable=False,
                                                                    ),
                                                                ],
                                                            ),
                                                        ],
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-uf-compare",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # ==================== ATO 4: SETORES & TABELA EXPLORÁVEL ====================
                    html.Section(
                        className="story-act",
                        children=[
                            html.Div(
                                className="section-head-split",
                                children=[
                                    _act_header(
                                        "04",
                                        "Estrutura setorial e base por UF",
                                        "Volume de trabalhadores versus remuneração média real por setor e consulta completa por estado",
                                        "sec-sectors",
                                    ),
                                    html.Div(
                                        className="sector-select-wrap",
                                        children=[
                                            html.Label("Abrangência", className="filter-label"),
                                            dcc.Dropdown(
                                                id="sector-loc-select",
                                                options=sector_loc_options,
                                                value="N1-1",
                                                clearable=False,
                                            ),
                                        ],
                                    ),
                                ],
                            ),
                            html.Div(id="sector-insight-box", className="insight-callout"),
                            dbc.Row(
                                className="g-4",
                                children=[
                                    dbc.Col(
                                        lg=5,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        "Radiografia setorial",
                                                        className="chart-card-title",
                                                    ),
                                                    html.Div(
                                                        "Pessoas ocupadas versus rendimento médio real por setor",
                                                        className="chart-card-subtitle",
                                                    ),
                                                    dcc.Graph(
                                                        id="graph-sector-quadrant",
                                                        config={"displayModeBar": False},
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                    dbc.Col(
                                        lg=7,
                                        children=[
                                            html.Div(
                                                className="editorial-card h-100",
                                                children=[
                                                    html.Div(
                                                        className="card-header-split mb-3",
                                                        children=[
                                                            html.Div(
                                                                children=[
                                                                    html.Div(
                                                                        "Tabela consolidada por UF",
                                                                        className="chart-card-title",
                                                                    ),
                                                                    html.Div(
                                                                        "Ordene pelas colunas ou filtre abaixo",
                                                                        className="chart-card-subtitle mb-0",
                                                                    ),
                                                                ]
                                                            ),
                                                            dcc.Input(
                                                                id="table-search-input",
                                                                type="text",
                                                                value="",
                                                                placeholder="Buscar estado ou região",
                                                                debounce=False,
                                                                className="table-search-input",
                                                            ),
                                                        ],
                                                    ),
                                                    dash_table.DataTable(
                                                        id="uf-data-table",
                                                        columns=[
                                                            {"name": "UF", "id": "uf_sigla"},
                                                            {"name": "Estado", "id": "uf_nome"},
                                                            {"name": "Região", "id": "regiao_nome"},
                                                            {"name": "Desoc. (%)", "id": "desocupacao", "type": "numeric", "format": pct_fmt},
                                                            {"name": "Renda (R$)", "id": "rendimento_real", "type": "numeric", "format": int_fmt},
                                                            {"name": "Inform. (%)", "id": "informalidade", "type": "numeric", "format": pct_fmt},
                                                            {"name": "Subutil. (%)", "id": "subutilizacao", "type": "numeric", "format": pct_fmt},
                                                            {"name": "Ocup. (mil)", "id": "ocupados_mil", "type": "numeric", "format": int_fmt},
                                                        ],
                                                        data=[],
                                                        sort_action="native",
                                                        filter_action="none",
                                                        page_size=10,
                                                        style_table={"overflowX": "auto"},
                                                        style_cell={
                                                            "fontFamily": "Geist, -apple-system, sans-serif",
                                                            "fontSize": "12px",
                                                            "padding": "8px 10px",
                                                            "textAlign": "left",
                                                        },
                                                        style_cell_conditional=[
                                                            {
                                                                "if": {"column_type": "numeric"},
                                                                "textAlign": "right",
                                                                "fontFamily": "Geist Mono, monospace",
                                                            }
                                                        ],
                                                        style_header={
                                                            "fontWeight": "500",
                                                            "fontSize": "11px",
                                                            "padding": "8px 10px",
                                                        },
                                                    ),
                                                ],
                                            )
                                        ],
                                    ),
                                ],
                            ),
                        ],
                    ),
                    # ==================== RODAPÉ ====================
                    html.Footer(
                        className="app-footer",
                        children=[
                            html.Div(
                                className="footer-inner",
                                children=[
                                    html.Div(
                                        children=[
                                            html.Span("Fontes oficiais: ", className="fw-medium"),
                                            "IBGE — PNAD Contínua Trimestral (Tabelas 4099, 5434, 5439, 5442, 8529), "
                                            "IBGE Localidades/Malhas GeoJSON e Banco Central do Brasil (API SGS)",
                                        ]
                                    ),
                                    html.Div(
                                        className="mono-num",
                                        children="Visualização de Dados · Unichristus 2026.2 · Feito por Mikhael Vinícius",
                                    ),
                                ],
                            )
                        ],
                    ),
                ],
            ),
        ],
    )
