"""Script CLI para popular/atualizar o banco SQLite a partir das APIs oficiais do IBGE e BCB."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.data_service import sync_all_sources  # noqa: E402


def main() -> int:
    print("Iniciando sincronização das APIs oficiais (Banco Central SGS + IBGE)...")
    summary = sync_all_sources(force_seed_path=True)
    print(f"Banco SQLite: {summary['db_path']} ({summary['size_kb']} KiB)")
    print("Contagens por tabela:")
    for table, count in summary["counts"].items():
        print(f"  - {table}: {count} registros")
    print("Status por etapa:")
    has_error = False
    for source, info in summary["step_results"].items():
        status = info["status"].upper()
        print(f"  - {source}: [{status}] {info['message']}")
        if info["status"] != "ok":
            has_error = True
    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
