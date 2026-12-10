"""Serviço analítico e de sincronização sobre o SQLite (sem chamadas HTTP no boot)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from src.api_client import (
    fetch_bcb_macro,
    fetch_ibge_geojson,
    fetch_ibge_sector_quarterly,
    fetch_ibge_uf_quarterly,
    fetch_ibge_ufs,
)
from src.config import REGION_ORDER, UF_METRIC_META, USER_AGENT
from src.database import (
    get_connection,
    get_db_summary,
    init_db,
    record_sync_status,
    resolve_db_path,
    save_geojson,
    upsert_macro_monthly,
    upsert_sector_quarterly,
    upsert_uf_quarterly,
    upsert_ufs,
)


def format_quarter_label(periodo: str) -> str:
    """Converte '202603' em '2026 T3' para leitura humana em gráficos e menus."""
    text = str(periodo).strip()
    if len(text) == 6 and text.isdigit():
        return f"{text[:4]} T{int(text[4:])}"
    return text


def format_brl(value: float | None, decimals: int = 0) -> str:
    """Formata valor monetário em padrão brasileiro (R$ 3.841 ou R$ 5,66)."""
    if value is None or pd.isna(value):
        return "—"
    formatted = f"{value:,.{decimals}f}"
    formatted = formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def format_pct(value: float | None, decimals: int = 1) -> str:
    """Formata percentual em padrão brasileiro (13,6%)."""
    if value is None or pd.isna(value):
        return "—"
    formatted = f"{value:.{decimals}f}".replace(".", ",")
    return f"{formatted}%"


def invalidate_data_cache() -> None:
    """Limpa caches em memória após sincronização ao vivo."""
    _load_bundle_cached.cache_clear()


@lru_cache(maxsize=4)
def _load_bundle_cached(db_path_str: str, version: int) -> dict[str, Any]:
    """Carrega datasets do SQLite para DataFrames pandas com colunas derivadas."""
    _ = version
    db_path = Path(db_path_str)
    if not db_path.exists():
        init_db(db_path)

    with get_connection(db_path) as conn:
        ufs_df = pd.read_sql_query(
            "SELECT uf_id, sigla, nome, regiao_id, regiao_sigla, regiao_nome FROM ufs ORDER BY sigla",
            conn,
        )
        macro_df = pd.read_sql_query(
            "SELECT * FROM macro_monthly ORDER BY date",
            conn,
        )
        uf_q_df = pd.read_sql_query(
            """
            SELECT
                q.periodo,
                q.uf_id,
                u.sigla AS uf_sigla,
                u.nome AS uf_nome,
                u.regiao_id,
                u.regiao_sigla,
                u.regiao_nome,
                q.desocupacao,
                q.subutilizacao,
                q.rendimento_real,
                q.informalidade,
                q.ocupados_mil
            FROM uf_quarterly q
            JOIN ufs u ON u.uf_id = q.uf_id
            ORDER BY q.periodo, u.sigla
            """,
            conn,
        )
        sector_df = pd.read_sql_query(
            "SELECT * FROM sector_quarterly ORDER BY periodo, localidade_id, setor_id",
            conn,
        )
        geo_row = conn.execute(
            "SELECT payload FROM geojson_cache WHERE key = 'br_ufs'"
        ).fetchone()
        geojson = json.loads(geo_row["payload"]) if geo_row else {"type": "FeatureCollection", "features": []}

        sync_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT source, status, records_count, last_sync, message FROM sync_metadata ORDER BY source"
            ).fetchall()
        ]

    if not macro_df.empty:
        macro_df["date_dt"] = pd.to_datetime(macro_df["date"])
        macro_df["year"] = macro_df["date_dt"].dt.year
        # Juro Real ex-post pela equação de Fisher: ((1 + selic) / (1 + ipca_12m) - 1) * 100
        valid_juro = macro_df["selic"].notna() & macro_df["ipca_12m"].notna()
        macro_df["juro_real"] = pd.NA
        macro_df.loc[valid_juro, "juro_real"] = (
            ((1.0 + macro_df.loc[valid_juro, "selic"] / 100.0)
             / (1.0 + macro_df.loc[valid_juro, "ipca_12m"] / 100.0)
             - 1.0)
            * 100.0
        )
        macro_df["juro_real"] = pd.to_numeric(macro_df["juro_real"], errors="coerce")
        macro_df["razao_sm"] = macro_df["rendimento_br"] / macro_df["salario_minimo"]
    else:
        macro_df["date_dt"] = pd.Series(dtype="datetime64[ns]")
        macro_df["year"] = pd.Series(dtype="int64")
        macro_df["juro_real"] = pd.Series(dtype="float64")
        macro_df["razao_sm"] = pd.Series(dtype="float64")

    if not uf_q_df.empty:
        uf_q_df["uf_id"] = uf_q_df["uf_id"].astype(str)
        uf_q_df["year"] = uf_q_df["periodo"].str[:4].astype(int)
        uf_q_df["periodo_label"] = uf_q_df["periodo"].map(format_quarter_label)
        uf_q_df["regiao_nome"] = pd.Categorical(
            uf_q_df["regiao_nome"], categories=REGION_ORDER, ordered=True
        )
    else:
        uf_q_df["year"] = pd.Series(dtype="int64")
        uf_q_df["periodo_label"] = pd.Series(dtype="str")

    if not sector_df.empty:
        sector_df["year"] = sector_df["periodo"].str[:4].astype(int)
        sector_df["periodo_label"] = sector_df["periodo"].map(format_quarter_label)
        sector_df["ocupados_mi"] = sector_df["ocupados_mil"] / 1000.0
    else:
        sector_df["year"] = pd.Series(dtype="int64")
        sector_df["periodo_label"] = pd.Series(dtype="str")
        sector_df["ocupados_mi"] = pd.Series(dtype="float64")

    return {
        "ufs": ufs_df,
        "macro": macro_df,
        "uf_quarterly": uf_q_df,
        "sector": sector_df,
        "geojson": geojson,
        "sync_meta": sync_rows,
    }


def load_data_bundle(version: int = 0, db_path: Path | None = None) -> dict[str, Any]:
    """Carrega dados analíticos em memória a partir do SQLite local."""
    resolved = db_path or resolve_db_path()
    return _load_bundle_cached(str(resolved), version)


def sync_all_sources(force_seed_path: bool = False, db_path: Path | None = None) -> dict[str, Any]:
    """Sincroniza todas as fontes oficiais (BCB SGS + IBGE) gravando no SQLite com tolerância a falhas parciais."""
    resolved = db_path or resolve_db_path(force_seed_path=force_seed_path)
    init_db(resolved)

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    results: dict[str, dict[str, Any]] = {}
    with get_connection(resolved) as conn:
        steps = [
            ("ibge_ufs", lambda: upsert_ufs(conn, fetch_ibge_ufs(session))),
            ("ibge_geojson", lambda: (save_geojson(conn, "br_ufs", fetch_ibge_geojson(session)) or 27)),
            ("bcb_macro", lambda: upsert_macro_monthly(conn, fetch_bcb_macro(session))),
            ("ibge_uf_pnad", lambda: upsert_uf_quarterly(conn, fetch_ibge_uf_quarterly(session))),
            ("ibge_setores", lambda: upsert_sector_quarterly(conn, fetch_ibge_sector_quarterly(session))),
        ]
        for source_name, runner in steps:
            try:
                count = int(runner())
                msg = f"Sincronizado com sucesso ({count} registros)."
                record_sync_status(conn, source_name, "ok", count, msg)
                results[source_name] = {"status": "ok", "count": count, "message": msg}
            except Exception as exc:  # noqa: BLE001
                err_msg = f"Fallback cache local mantido: {exc}"
                record_sync_status(conn, source_name, "error", 0, err_msg[:240])
                results[source_name] = {"status": "error", "count": 0, "message": err_msg}
        conn.commit()

    invalidate_data_cache()
    summary = get_db_summary(resolved)
    summary["step_results"] = results
    return summary


def _latest_with_yoy(df: pd.DataFrame, col: str) -> tuple[float | None, float | None, str]:
    """Retorna último valor válido de uma coluna macro, delta em 12 meses e data."""
    valid = df.dropna(subset=[col]).sort_values("date")
    if valid.empty:
        return None, None, "—"
    last_row = valid.iloc[-1]
    val = float(last_row[col])
    ref_date = str(last_row["date"])[:7]
    target_prev = (pd.to_datetime(last_row["date"]) - pd.DateOffset(months=12)).strftime("%Y-%m-%d")
    prev_match = valid[valid["date"] == target_prev]
    if prev_match.empty:
        prev_match = valid[valid["date"] <= target_prev].tail(1)
    delta = val - float(prev_match.iloc[0][col]) if not prev_match.empty else None
    return val, delta, ref_date


def _format_pp_delta(delta: float | None, decimals: int = 1) -> str:
    """Formata variação em pontos percentuais sem corromper 'p.p.'."""
    if delta is None:
        return "Sem base 12m"
    num_str = f"{delta:+.{decimals}f}".replace(".", ",")
    return f"{num_str} p.p. em 12m"


def compute_macro_kpis(macro_df: pd.DataFrame, uf_df: pd.DataFrame, year_range: list[int] | None = None) -> list[dict[str, Any]]:
    """Calcula os 5 KPIs executivos do painel considerando o intervalo de anos filtrado."""
    if macro_df.empty:
        return []

    filtered = macro_df
    if year_range and len(year_range) == 2:
        filtered = macro_df[(macro_df["year"] >= year_range[0]) & (macro_df["year"] <= year_range[1])]
        if filtered.empty:
            filtered = macro_df

    selic, selic_d, selic_dt = _latest_with_yoy(filtered, "selic")
    ipca, ipca_d, ipca_dt = _latest_with_yoy(filtered, "ipca_12m")
    juro, juro_d, juro_dt = _latest_with_yoy(filtered, "juro_real")
    desoc, desoc_d, desoc_dt = _latest_with_yoy(filtered, "desocupacao_br")
    renda, renda_d, renda_dt = _latest_with_yoy(filtered, "rendimento_br")

    # Fallback para desocupação/renda nacional ponderada caso a série BCB esteja ausente
    if desoc is None and not uf_df.empty:
        last_p = uf_df["periodo"].max()
        sub = uf_df[uf_df["periodo"] == last_p]
        if not sub.empty and sub["ocupados_mil"].notna().any():
            desoc = float((sub["desocupacao"] * sub["ocupados_mil"]).sum() / sub["ocupados_mil"].sum())
            desoc_dt = format_quarter_label(last_p)

    renda_pct_yoy = None
    if renda is not None and renda_d is not None and (renda - renda_d) != 0:
        renda_pct_yoy = (renda_d / (renda - renda_d)) * 100.0

    return [
        {
            "id": "desocupacao",
            "title": "Desocupação Brasil",
            "value": format_pct(desoc, 1),
            "delta": _format_pp_delta(desoc_d, 1),
            "delta_good": (desoc_d is not None and desoc_d <= 0),
            "ref": f"Ref. {desoc_dt} · BCB/PNAD",
        },
        {
            "id": "rendimento",
            "title": "Rendimento Médio Real",
            "value": format_brl(renda, 0),
            "delta": f"{renda_pct_yoy:+.1f}% real em 12m".replace(".", ",") if renda_pct_yoy is not None else "Sem base 12m",
            "delta_good": (renda_pct_yoy is not None and renda_pct_yoy >= 0),
            "ref": f"Ref. {renda_dt} · BCB/PNAD",
        },
        {
            "id": "ipca",
            "title": "Inflação (IPCA 12m)",
            "value": format_pct(ipca, 2),
            "delta": _format_pp_delta(ipca_d, 2),
            "delta_good": (ipca_d is not None and ipca_d <= 0),
            "ref": f"Ref. {ipca_dt} · BCB/IBGE",
        },
        {
            "id": "selic",
            "title": "Taxa Selic Anualizada",
            "value": format_pct(selic, 2),
            "delta": _format_pp_delta(selic_d, 2),
            "delta_good": None,
            "ref": f"Ref. {selic_dt} · BCB SGS",
        },
        {
            "id": "juro_real",
            "title": "Juro Real Ex-Post",
            "value": format_pct(juro, 2),
            "delta": _format_pp_delta(juro_d, 2),
            "delta_good": None,
            "ref": f"Ref. {juro_dt} · Fisher (Selic/IPCA)",
        },
    ]


def build_macro_insight(macro_df: pd.DataFrame, year_range: list[int]) -> str:
    """Gera texto analítico em português refletindo o recorte temporal selecionado."""
    sub = macro_df[(macro_df["year"] >= year_range[0]) & (macro_df["year"] <= year_range[1])]
    if sub.empty:
        return "Selecione um intervalo de anos válido para analisar o ciclo macroeconômico."

    peak_unemp_row = sub.dropna(subset=["desocupacao_br"]).sort_values("desocupacao_br").tail(1)
    low_unemp_row = sub.dropna(subset=["desocupacao_br"]).sort_values("desocupacao_br").head(1)
    peak_ipca_row = sub.dropna(subset=["ipca_12m"]).sort_values("ipca_12m").tail(1)
    latest_valid = sub.dropna(subset=["selic", "ipca_12m"]).tail(1)

    parts = [f"Entre {year_range[0]} e {year_range[1]}, "]
    if not peak_unemp_row.empty and not low_unemp_row.empty:
        p_u = peak_unemp_row.iloc[0]
        l_u = low_unemp_row.iloc[0]
        parts.append(
            f"a desocupação nacional oscilou do pico de {format_pct(p_u['desocupacao_br'], 1)} "
            f"({str(p_u['date'])[:7]}) até a mínima de {format_pct(l_u['desocupacao_br'], 1)} "
            f"({str(l_u['date'])[:7]}). "
        )
    if not peak_ipca_row.empty:
        pk = peak_ipca_row.iloc[0]
        parts.append(
            f"A inflação acumulada em 12 meses atingiu o máximo do recorte em {str(pk['date'])[:7]} "
            f"({format_pct(pk['ipca_12m'], 2)}). "
        )
    if not latest_valid.empty:
        lv = latest_valid.iloc[0]
        parts.append(
            f"No fechamento do período ({str(lv['date'])[:7]}), a Selic em {format_pct(lv['selic'], 2)} "
            f"contra um IPCA de {format_pct(lv['ipca_12m'], 2)} implica juro real ex-post de "
            f"{format_pct(lv['juro_real'], 2)}."
        )
    return "".join(parts)


def build_geo_insight(
    uf_df: pd.DataFrame,
    periodo: str,
    metric: str,
    regions: list[str] | None,
    selected_uf: str,
) -> str:
    """Gera insight dinâmico sobre desigualdade regional e posição do estado selecionado."""
    meta = UF_METRIC_META[metric]
    snap = uf_df[uf_df["periodo"] == periodo].dropna(subset=[metric])
    if regions:
        snap_reg = snap[snap["regiao_nome"].isin(regions)]
        if not snap_reg.empty:
            snap = snap_reg

    if snap.empty:
        return f"Sem observações disponíveis para {meta['label']} em {format_quarter_label(periodo)}."

    top_row = snap.sort_values(metric, ascending=False).iloc[0]
    bot_row = snap.sort_values(metric, ascending=True).iloc[0]
    fmt_fn = (lambda v: format_brl(v, 0)) if meta["unit"] == "R$" else (lambda v: format_pct(v, 1))

    sel_rows = uf_df[(uf_df["periodo"] == periodo) & (uf_df["uf_sigla"] == selected_uf)]
    sel_txt = ""
    if not sel_rows.empty and pd.notna(sel_rows.iloc[0][metric]):
        sr = sel_rows.iloc[0]
        sel_txt = f" O estado em foco ({sr['uf_nome']} — {sr['uf_sigla']}) registra {fmt_fn(sr[metric])}."

    return (
        f"Em {format_quarter_label(periodo)}, o recorte selecionado mostra amplitude entre "
        f"{top_row['uf_sigla']} ({fmt_fn(top_row[metric])}) e {bot_row['uf_sigla']} ({fmt_fn(bot_row[metric])}) "
        f"no indicador {meta['short']}.{sel_txt}"
    )


def build_sector_insight(sector_df: pd.DataFrame, periodo: str, localidade_id: str = "N1-1") -> str:
    """Resume os setores de maior volume de emprego e maior rendimento no recorte."""
    sub = sector_df[
        (sector_df["periodo"] == periodo) & (sector_df["localidade_id"] == localidade_id)
    ].dropna(subset=["ocupados_mil", "rendimento_real"])

    if sub.empty:
        return f"Sem dados setoriais disponíveis para {format_quarter_label(periodo)}."

    loc_name = sub.iloc[0]["localidade_nome"]
    top_emp = sub.sort_values("ocupados_mil", ascending=False).iloc[0]
    top_inc = sub.sort_values("rendimento_real", ascending=False).iloc[0]
    low_inc = sub.sort_values("rendimento_real", ascending=True).iloc[0]
    ratio = top_inc["rendimento_real"] / low_inc["rendimento_real"] if low_inc["rendimento_real"] else 0.0

    ocupados_fmt = f"{top_emp['ocupados_mi']:.2f}".replace(".", ",")
    ratio_fmt = f"{ratio:.1f}".replace(".", ",")
    return (
        f"Em {loc_name} ({format_quarter_label(periodo)}), '{top_emp['setor_nome']}' lidera em geração de vagas "
        f"com {ocupados_fmt} milhões de ocupados. Já '{top_inc['setor_nome']}' registra o maior rendimento médio "
        f"({format_brl(top_inc['rendimento_real'], 0)}), equivalente a {ratio_fmt}x o valor de '{low_inc['setor_nome']}' "
        f"({format_brl(low_inc['rendimento_real'], 0)})."
    )
