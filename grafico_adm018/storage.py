"""Rotinas de armazenamento local.

Hoje o app trabalha com um JSON 'em vigor' na pasta json_data/.
- ao atualizar, o app apaga JSONs antigos
- salva um único arquivo dados_<centro>.json
- ao abrir o app, tenta reusar o JSON existente
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .config import JSON_DIR


def limpar_json_anteriores() -> None:
    """Remove todos os arquivos .json existentes na pasta JSON_DIR."""
    if JSON_DIR.exists():
        for old in JSON_DIR.glob("*.json"):
            try:
                old.unlink()
            except FileNotFoundError:
                pass


def get_existing_json_file() -> Optional[Path]:
    """Retorna o JSON existente mais recente dentro da pasta JSON_DIR."""
    if not JSON_DIR.exists():
        return None

    files = [p for p in JSON_DIR.glob("*.json") if p.is_file()]
    if not files:
        return None

    return max(files, key=lambda p: p.stat().st_mtime)
