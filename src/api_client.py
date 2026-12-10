"""Clientes HTTP resilientes para APIs oficiais do Banco Central (SGS) e IBGE."""

from __future__ import annotations

import time
from typing import Any

import requests

from src.config import (
    BCB_END_DATE,
    BCB_SERIES,
    BCB_START_DATE,
    HTTP_MAX_RETRIES,
    HTTP_TIMEOUT_SECONDS,
    IBGE_ESTADOS_URL,
    IBGE_GEOJSON_URL,
    IBGE_SECTOR_INCOME_URL,
    IBGE_SECTOR_OCCUPIED_URL,
    IBGE_UF_ENDPOINTS,
    SECTOR_LABELS,
    USER_AGENT,
)


def parse_ibge_float(raw_value: Any) -> float | None:
    """Converte valores numéricos das APIs IBGE tratando marcadores nulos('-', '..', '...', 'X')."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if text in {"", "-", "..", "...", "X", "x", "None", "null"}:
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def parse_bcb_date(raw_date: str) -> str:
    """Converte data BCB 'dd/mm/yyyy' para formato ISO 'YYYY-MM-DD'."""
    parts = raw_date.strip().split("/")
    if len(parts) != 3:
        raise ValueError(f"Data BCB inválida: {raw_date!r}")
    day, month, year = parts
    return f"{year}-{month.zfill(2)}-{day.zfill(2)}"


def _create_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    return session


def fetch_json(url: str, session: requests.Session | None = None) -> Any:
    """Executa GET JSON com timeout e retries com backoff exponencial curto."""
    client = session or _create_session()
    last_error: Exception | None = None
    for attempt in range(HTTP_MAX_RETRIES + 1):
        try:
            resp = client.get(url, timeout=HTTP_TIMEOUT_SECONDS)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < HTTP_MAX_RETRIES:
                time.sleep(0.8 * (attempt + 1))
    raise RuntimeError(f"Falha ao consultar {url}: {last_error}") from last_error


def fetch_bcb_macro(session: requests.Session | None = None) -> list[tuple]:
    """Busca e alinha mensalmente as 8 séries macroeconômicas do Banco Central SGS."""
    client = session or _create_session()
    monthly_map: dict[str, dict[str, float | None]] = {}

    for col_name, (code, _) in BCB_SERIES.items():
        url = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
            f"?formato=json&dataInicial={BCB_START_DATE}&dataFinal={BCB_END_DATE}"
        )
        payload = fetch_json(url, client)
        if not isinstance(payload, list):
            raise ValueError(f"Resposta inesperada do BCB para série {code}")

        for item in payload:
            iso_date = parse_bcb_date(item["data"])
            # Alinha pela chave YYYY-MM-01 para consolidação mensal limpa
            month_key = f"{iso_date[:7]}-01"
            val = parse_ibge_float(item.get("valor"))
            monthly_map.setdefault(month_key, {})[col_name] = val

    rows = []
    for month_key in sorted(monthly_map.keys()):
        entry = monthly_map[month_key]
        rows.append(
            (
                month_key,
                entry.get("selic"),
                entry.get("ipca_mensal"),
                entry.get("ipca_12m"),
                entry.get("dolar"),
                entry.get("desocupacao_br"),
                entry.get("rendimento_br"),
                entry.get("salario_minimo"),
                entry.get("ibc_br"),
            )
        )
    return rows


def fetch_ibge_ufs(session: requests.Session | None = None) -> list[tuple[str, str, str, str, str, str]]:
    """Busca os 27 estados brasileiros e suas macrorregiões na API Localidades."""
    payload = fetch_json(IBGE_ESTADOS_URL, session)
    rows: list[tuple[str, str, str, str, str, str]] = []
    for uf in payload:
        regiao = uf["regiao"]
        rows.append(
            (
                str(uf["id"]),
                str(uf["sigla"]),
                str(uf["nome"]),
                str(regiao["id"]),
                str(regiao["sigla"]),
                str(regiao["nome"]),
            )
        )
    rows.sort(key=lambda r: r[1])
    return rows


def fetch_ibge_geojson(session: requests.Session | None = None) -> dict:
    """Busca a malha GeoJSON oficial simplificada das 27 UFs."""
    geo = fetch_json(IBGE_GEOJSON_URL, session)
    features = geo.get("features", [])
    if len(features) != 27:
        raise ValueError(f"GeoJSON inesperado: esperadas 27 UFs, recebidas {len(features)}")
    for feat in features:
        props = feat.setdefault("properties", {})
        if "codarea" in props:
            props["codarea"] = str(props["codarea"])
    return geo


def fetch_ibge_uf_quarterly(session: requests.Session | None = None) -> list[tuple]:
    """Busca e consolida (LEFT JOIN lógico) os indicadores PNAD Contínua dos 27 estados."""
    client = session or _create_session()
    combined: dict[tuple[str, str], dict[str, float | None]] = {}

    for metric_name, url in IBGE_UF_ENDPOINTS.items():
        payload = fetch_json(url, client)
        series_list = payload[0]["resultados"][0]["series"]
        for item in series_list:
            uf_id = str(item["localidade"]["id"])
            for periodo, raw_val in item["serie"].items():
                key = (str(periodo), uf_id)
                combined.setdefault(key, {})[metric_name] = parse_ibge_float(raw_val)

    rows = []
    for (periodo, uf_id) in sorted(combined.keys()):
        vals = combined[(periodo, uf_id)]
        rows.append(
            (
                periodo,
                uf_id,
                vals.get("desocupacao"),
                vals.get("subutilizacao"),
                vals.get("rendimento_real"),
                vals.get("informalidade"),
                vals.get("ocupados_mil"),
            )
        )
    return rows


def fetch_ibge_sector_quarterly(session: requests.Session | None = None) -> list[tuple]:
    """Busca ocupação e rendimento médio real por setor econômico (Brasil + 5 Regiões)."""
    client = session or _create_session()
    occupied_json = fetch_json(IBGE_SECTOR_OCCUPIED_URL, client)
    income_json = fetch_json(IBGE_SECTOR_INCOME_URL, client)

    merged: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _consume(payload: list[dict], field_name: str) -> None:
        for result in payload[0]["resultados"]:
            cat_dict = result["classificacoes"][0]["categoria"]
            setor_id, _ = next(iter(cat_dict.items()))
            setor_id = str(setor_id)
            if setor_id not in SECTOR_LABELS:
                continue
            setor_nome = SECTOR_LABELS[setor_id]
            for s_entry in result["series"]:
                loc = s_entry["localidade"]
                nivel = str(loc["nivel"]["id"])
                # Prefixa pelo nível territorial porque N1 (Brasil) e N2 (Norte) compartilham id='1'
                loc_id = f"{nivel}-{loc['id']}"
                loc_nome = str(loc["nome"])
                for periodo, raw_val in s_entry["serie"].items():
                    key = (str(periodo), loc_id, setor_id)
                    bucket = merged.setdefault(
                        key,
                        {
                            "loc_nome": loc_nome,
                            "nivel": nivel,
                            "setor_nome": setor_nome,
                        },
                    )
                    bucket[field_name] = parse_ibge_float(raw_val)

    _consume(occupied_json, "ocupados_mil")
    _consume(income_json, "rendimento_real")

    rows = []
    for (periodo, loc_id, setor_id) in sorted(merged.keys()):
        item = merged[(periodo, loc_id, setor_id)]
        rows.append(
            (
                periodo,
                loc_id,
                item["loc_nome"],
                item["nivel"],
                setor_id,
                item["setor_nome"],
                item.get("ocupados_mil"),
                item.get("rendimento_real"),
            )
        )
    return rows
