"""Suite de testes automatizados para dados, gráficos, rotas e callbacks Dash."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import app, server  # noqa: E402
from src.api_client import parse_bcb_date, parse_ibge_float  # noqa: E402
from src.charts import (  # noqa: E402
    build_animated_bubble_chart,
    build_brazil_choropleth,
    build_macro_labor_chart,
    build_macro_policy_chart,
    build_sector_chart,
    build_uf_comparison_chart,
    build_uf_ranking_chart,
)
from src.config import SEED_DB_PATH, SECTOR_LABELS  # noqa: E402
from src.data_service import (  # noqa: E402
    build_geo_insight,
    build_macro_insight,
    build_sector_insight,
    compute_macro_kpis,
    format_quarter_label,
    load_data_bundle,
)


def test_parsers_defensive() -> None:
    assert parse_ibge_float("12.5") == 12.5
    assert parse_ibge_float("12,5") == 12.5
    for empty_marker in (None, "", "-", "..", "...", "X"):
        assert parse_ibge_float(empty_marker) is None
    assert parse_bcb_date("01/12/2026") == "2026-12-01"


def test_sqlite_seed_integrity() -> None:
    assert SEED_DB_PATH.exists(), "Banco seed data/economia_brasil.db deve existir."
    # Garante compatibilidade confortável com limite de 80 MiB da Plotly Cloud
    assert SEED_DB_PATH.stat().st_size < 2 * 1024 * 1024

    bundle = load_data_bundle()
    ufs = bundle["ufs"]
    macro = bundle["macro"]
    uf_q = bundle["uf_quarterly"]
    sector = bundle["sector"]
    geojson = bundle["geojson"]

    assert len(ufs) == 27
    assert len(macro) >= 130
    assert len(uf_q) >= 1100
    assert set(sector["setor_id"].unique()) == set(SECTOR_LABELS.keys())
    assert set(sector["localidade_id"].unique()) == {"N1-1", "N2-1", "N2-2", "N2-3", "N2-4", "N2-5"}

    # Verifica correspondência 100% entre codarea do GeoJSON e uf_id
    geo_ids = {str(feat["properties"]["codarea"]) for feat in geojson["features"]}
    assert len(geo_ids) == 27
    assert geo_ids == set(ufs["uf_id"].astype(str))


def test_derived_metrics_and_insights() -> None:
    bundle = load_data_bundle()
    macro = bundle["macro"]
    uf_q = bundle["uf_quarterly"]
    sector = bundle["sector"]

    assert macro["juro_real"].notna().sum() > 120
    kpis = compute_macro_kpis(macro, uf_q, [2015, 2026])
    assert len(kpis) == 5
    for k in kpis:
        assert "p,p," not in k["delta"]
        assert k["value"] != "—"

    last_p = uf_q["periodo"].max()
    assert format_quarter_label("202603") == "2026 T3"
    assert "Selic" in build_macro_insight(macro, [2015, 2026])
    assert "CE" in build_geo_insight(uf_q, last_p, "desocupacao", None, "CE")
    assert "milhões de ocupados" in build_sector_insight(sector, last_p, "N1-1")


def test_all_seven_charts_light_and_dark() -> None:
    bundle = load_data_bundle()
    macro = bundle["macro"]
    uf_q = bundle["uf_quarterly"]
    sector = bundle["sector"]
    geojson = bundle["geojson"]
    last_p = uf_q["periodo"].max()

    for theme in ("light", "dark"):
        figs = [
            build_macro_policy_chart(macro, [2015, 2026], theme_name=theme),
            build_macro_labor_chart(macro, [2015, 2026], "ibc_br", theme_name=theme),
            build_macro_labor_chart(macro, [2015, 2026], "dolar", theme_name=theme),
            build_brazil_choropleth(uf_q, geojson, last_p, "desocupacao", "CE", ["Nordeste"], theme_name=theme),
            build_uf_ranking_chart(uf_q, last_p, "rendimento_real", "CE", None, theme_name=theme),
            build_animated_bubble_chart(uf_q, [2018, 2026], None, theme_name=theme),
            build_uf_comparison_chart(uf_q, ["CE", "SP", "DF"], "informalidade", [2015, 2026], "CE", theme_name=theme),
            build_sector_chart(sector, last_p, "N1-1", theme_name=theme),
        ]
        for fig in figs:
            assert len(fig.data) >= 1
        assert len(figs[5].frames) >= 20


def test_dash_routes_and_callbacks_end_to_end() -> None:
    client = server.test_client()

    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert b"Pulso Econ" in home_resp.data

    layout_resp = client.get("/_dash-layout")
    assert layout_resp.status_code == 200
    layout_json = layout_resp.get_json()
    assert layout_json is not None

    deps_resp = client.get("/_dash-dependencies")
    assert deps_resp.status_code == 200
    deps = deps_resp.get_json()
    assert len(deps) >= 8

    # Simula clique no mapa (São Paulo -> uf_id 35, sigla SP) via callback real Dash
    click_payload = {
        "output": "selected-uf-store.data",
        "outputs": {"id": "selected-uf-store", "property": "data"},
        "inputs": [
            {
                "id": "graph-brazil-map",
                "property": "clickData",
                "value": {"points": [{"location": "35", "customdata": ["SP", "São Paulo", "Sudeste"]}]},
            },
            {"id": "btn-reset-uf", "property": "n_clicks", "value": None},
        ],
        "changedPropIds": ["graph-brazil-map.clickData"],
        "state": [
            {"id": "selected-uf-store", "property": "data", "value": "CE"},
            {"id": "sync-version", "property": "data", "value": 0},
        ],
    }
    cb_resp = client.post(
        "/_dash-update-component",
        data=json.dumps(click_payload),
        content_type="application/json",
    )
    assert cb_resp.status_code == 200
    assert cb_resp.get_json()["response"]["selected-uf-store"]["data"] == "SP"

    # Simula exportação CSV filtrada para a região Nordeste
    csv_payload = {
        "output": "download-uf-csv.data",
        "outputs": {"id": "download-uf-csv", "property": "data"},
        "inputs": [{"id": "btn-export-csv", "property": "n_clicks", "value": 1}],
        "changedPropIds": ["btn-export-csv.n_clicks"],
        "state": [
            {"id": "filter-year-range", "property": "value", "value": [2024, 2026]},
            {"id": "filter-regions", "property": "value", "value": ["Nordeste"]},
            {"id": "sync-version", "property": "data", "value": 0},
        ],
    }
    csv_resp = client.post(
        "/_dash-update-component",
        data=json.dumps(csv_payload),
        content_type="application/json",
    )
    assert csv_resp.status_code == 200
    dl = csv_resp.get_json()["response"]["download-uf-csv"]["data"]
    assert dl["filename"] == "pulso_economico_brasil_ufs.csv"
    assert "CE" in dl["content"]
    assert "SP" not in dl["content"]
