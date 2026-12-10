"""Camada de persistência SQLite com fallback seguro de diretório gravável para Plotly Cloud."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from src.config import CLOUD_PERSISTENT_DIR, SEED_DB_PATH

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ufs (
    uf_id TEXT PRIMARY KEY,
    sigla TEXT UNIQUE NOT NULL,
    nome TEXT NOT NULL,
    regiao_id TEXT NOT NULL,
    regiao_sigla TEXT NOT NULL,
    regiao_nome TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS macro_monthly (
    date TEXT PRIMARY KEY,
    selic REAL,
    ipca_mensal REAL,
    ipca_12m REAL,
    dolar REAL,
    desocupacao_br REAL,
    rendimento_br REAL,
    salario_minimo REAL,
    ibc_br REAL
);

CREATE TABLE IF NOT EXISTS uf_quarterly (
    periodo TEXT NOT NULL,
    uf_id TEXT NOT NULL,
    desocupacao REAL,
    subutilizacao REAL,
    rendimento_real REAL,
    informalidade REAL,
    ocupados_mil REAL,
    PRIMARY KEY (periodo, uf_id)
);

CREATE TABLE IF NOT EXISTS sector_quarterly (
    periodo TEXT NOT NULL,
    localidade_id TEXT NOT NULL,
    localidade_nome TEXT NOT NULL,
    nivel TEXT NOT NULL,
    setor_id TEXT NOT NULL,
    setor_nome TEXT NOT NULL,
    ocupados_mil REAL,
    rendimento_real REAL,
    PRIMARY KEY (periodo, localidade_id, setor_id)
);

CREATE TABLE IF NOT EXISTS geojson_cache (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_metadata (
    source TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    records_count INTEGER NOT NULL,
    last_sync TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_uf_quarterly_periodo ON uf_quarterly (periodo);
CREATE INDEX IF NOT EXISTS idx_sector_quarterly_loc ON sector_quarterly (localidade_id, periodo);
"""


def _is_writable_dir(directory: Path) -> bool:
    """Verifica se um diretório existe (ou pode ser criado) e aceita escrita."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _copy_seed_if_needed(target_path: Path) -> None:
    """Copia o banco seed versionado para o destino gravável na primeira execução."""
    if target_path.exists() and target_path.stat().st_size > 0:
        return
    if SEED_DB_PATH.exists() and SEED_DB_PATH.resolve() != target_path.resolve():
        target_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(SEED_DB_PATH, target_path)


def resolve_db_path(force_seed_path: bool = False) -> Path:
    """Resolve o caminho SQLite gravável priorizando storage persistente `/data`, local e `/tmp`."""
    if force_seed_path:
        SEED_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        return SEED_DB_PATH

    env_path = os.environ.get("DASH_DB_PATH")
    if env_path:
        custom = Path(env_path)
        if _is_writable_dir(custom.parent):
            _copy_seed_if_needed(custom)
            return custom

    if CLOUD_PERSISTENT_DIR.exists() and _is_writable_dir(CLOUD_PERSISTENT_DIR):
        cloud_db = CLOUD_PERSISTENT_DIR / "economia_brasil.db"
        _copy_seed_if_needed(cloud_db)
        return cloud_db

    if _is_writable_dir(SEED_DB_PATH.parent):
        return SEED_DB_PATH

    tmp_db = Path("/tmp") / "economia_brasil.db"
    _copy_seed_if_needed(tmp_db)
    return tmp_db


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    """Abre conexão SQLite com WAL quando possível e row_factory configurado."""
    resolved = db_path or resolve_db_path()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = OFF;")
    return conn


def init_db(db_path: Path | None = None) -> Path:
    """Inicializa todas as tabelas e índices no SQLite."""
    resolved = db_path or resolve_db_path()
    with get_connection(resolved) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    return resolved


def now_iso() -> str:
    """Retorna timestamp UTC formatado para metadados de sincronização."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def upsert_ufs(conn: sqlite3.Connection, rows: Iterable[tuple[str, str, str, str, str, str]]) -> int:
    data = list(rows)
    conn.executemany(
        """
        INSERT INTO ufs (uf_id, sigla, nome, regiao_id, regiao_sigla, regiao_nome)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(uf_id) DO UPDATE SET
            sigla=excluded.sigla,
            nome=excluded.nome,
            regiao_id=excluded.regiao_id,
            regiao_sigla=excluded.regiao_sigla,
            regiao_nome=excluded.regiao_nome
        """,
        data,
    )
    return len(data)


def upsert_macro_monthly(
    conn: sqlite3.Connection,
    rows: Iterable[tuple[str, float | None, float | None, float | None, float | None, float | None, float | None, float | None, float | None]],
) -> int:
    data = list(rows)
    conn.executemany(
        """
        INSERT INTO macro_monthly (
            date, selic, ipca_mensal, ipca_12m, dolar,
            desocupacao_br, rendimento_br, salario_minimo, ibc_br
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(date) DO UPDATE SET
            selic=COALESCE(excluded.selic, macro_monthly.selic),
            ipca_mensal=COALESCE(excluded.ipca_mensal, macro_monthly.ipca_mensal),
            ipca_12m=COALESCE(excluded.ipca_12m, macro_monthly.ipca_12m),
            dolar=COALESCE(excluded.dolar, macro_monthly.dolar),
            desocupacao_br=COALESCE(excluded.desocupacao_br, macro_monthly.desocupacao_br),
            rendimento_br=COALESCE(excluded.rendimento_br, macro_monthly.rendimento_br),
            salario_minimo=COALESCE(excluded.salario_minimo, macro_monthly.salario_minimo),
            ibc_br=COALESCE(excluded.ibc_br, macro_monthly.ibc_br)
        """,
        data,
    )
    return len(data)


def upsert_uf_quarterly(
    conn: sqlite3.Connection,
    rows: Iterable[tuple[str, str, float | None, float | None, float | None, float | None, float | None]],
) -> int:
    data = list(rows)
    conn.executemany(
        """
        INSERT INTO uf_quarterly (
            periodo, uf_id, desocupacao, subutilizacao, rendimento_real, informalidade, ocupados_mil
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(periodo, uf_id) DO UPDATE SET
            desocupacao=COALESCE(excluded.desocupacao, uf_quarterly.desocupacao),
            subutilizacao=COALESCE(excluded.subutilizacao, uf_quarterly.subutilizacao),
            rendimento_real=COALESCE(excluded.rendimento_real, uf_quarterly.rendimento_real),
            informalidade=COALESCE(excluded.informalidade, uf_quarterly.informalidade),
            ocupados_mil=COALESCE(excluded.ocupados_mil, uf_quarterly.ocupados_mil)
        """,
        data,
    )
    return len(data)


def upsert_sector_quarterly(
    conn: sqlite3.Connection,
    rows: Iterable[tuple[str, str, str, str, str, str, float | None, float | None]],
) -> int:
    conn.execute("DELETE FROM sector_quarterly WHERE localidade_id NOT LIKE '%-%'")
    data = list(rows)
    conn.executemany(
        """
        INSERT INTO sector_quarterly (
            periodo, localidade_id, localidade_nome, nivel, setor_id, setor_nome, ocupados_mil, rendimento_real
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(periodo, localidade_id, setor_id) DO UPDATE SET
            localidade_nome=excluded.localidade_nome,
            nivel=excluded.nivel,
            setor_nome=excluded.setor_nome,
            ocupados_mil=COALESCE(excluded.ocupados_mil, sector_quarterly.ocupados_mil),
            rendimento_real=COALESCE(excluded.rendimento_real, sector_quarterly.rendimento_real)
        """,
        data,
    )
    return len(data)


def save_geojson(conn: sqlite3.Connection, key: str, geojson_obj: dict) -> None:
    compact = json.dumps(geojson_obj, separators=(",", ":"), ensure_ascii=False)
    conn.execute(
        """
        INSERT INTO geojson_cache (key, payload, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            payload=excluded.payload,
            updated_at=excluded.updated_at
        """,
        (key, compact, now_iso()),
    )


def record_sync_status(
    conn: sqlite3.Connection,
    source: str,
    status: str,
    records_count: int,
    message: str,
) -> None:
    conn.execute(
        """
        INSERT INTO sync_metadata (source, status, records_count, last_sync, message)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(source) DO UPDATE SET
            status=excluded.status,
            records_count=excluded.records_count,
            last_sync=excluded.last_sync,
            message=excluded.message
        """,
        (source, status, records_count, now_iso(), message),
    )


def get_db_summary(db_path: Path | None = None) -> dict:
    """Retorna contagens e metadados de sincronização do banco SQLite."""
    resolved = db_path or resolve_db_path()
    with get_connection(resolved) as conn:
        counts = {}
        for table in ("ufs", "macro_monthly", "uf_quarterly", "sector_quarterly"):
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        sync_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT source, status, records_count, last_sync, message FROM sync_metadata ORDER BY source"
            ).fetchall()
        ]
    size_kb = resolved.stat().st_size / 1024 if resolved.exists() else 0.0
    return {
        "db_path": str(resolved),
        "size_kb": round(size_kb, 1),
        "counts": counts,
        "sync": sync_rows,
    }
