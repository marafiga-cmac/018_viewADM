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


def limpar_json_anteriores(ano: Optional[int] = None, centro: Optional[str] = None) -> None:
    """Remove arquivos JSON específicos ou todos se não informado."""
    if not JSON_DIR.exists():
        return
    
    pattern = "*.json"
    if ano and centro:
        pattern = f"dados_{ano}_{centro.lower()}.json"
        
    for old in JSON_DIR.glob(pattern):
        try:
            old.unlink()
        except FileNotFoundError:
            pass


def get_existing_json_file(ano: Optional[int] = None, centro: Optional[str] = None) -> Optional[Path]:
    """Retorna o JSON que corresponde ao ano/centro ou o mais recente."""
    if not JSON_DIR.exists():
        return None

    if ano and centro:
        target = JSON_DIR / f"dados_{ano}_{centro.lower()}.json"
        if target.exists():
            return target

    files = [p for p in JSON_DIR.glob("*.json") if p.is_file()]
    if not files:
        return None

    return max(files, key=lambda p: p.stat().st_mtime)
