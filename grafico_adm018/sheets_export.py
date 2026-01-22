"""Exportação do Google Sheets para JSON estruturado.

A regra atual:
- cabeçalho sempre na linha 10
- ignora abas em EXCLUDED_TABS
- salva um JSON único por atualização
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import gspread

from .config import EXCLUDED_TABS, JSON_DIR
from .storage import limpar_json_anteriores


def export_sheets_structured(gc: gspread.Client, spreadsheet_id: str, centro: str) -> Path:
    """Lê abas do Sheets e salva JSON estruturado em json_data/.

    Estrutura do JSON:
    {
      "centro": "CMAC" ou "CMAP",
      "spreadsheetId": "...",
      "generated_at": "...",
      "sheets": {
         "NomeAba": {
             "headers": [...],
             "rows": [ {header: valor, ...}, ... ]
         }
      }
    }
    """
    sh = gc.open_by_key(spreadsheet_id)

    result = {
        "centro": centro,
        "spreadsheetId": spreadsheet_id,
        "generated_at": datetime.now().isoformat(),
        "sheets": {},
    }

    header_idx = 9  # linha 10 (0-based)

    for ws in sh.worksheets():
        if ws.title in EXCLUDED_TABS:
            continue

        vals = ws.get_all_values()
        if len(vals) <= header_idx:
            continue

        headers = [h.strip() for h in vals[header_idx]]
        data_rows = vals[header_idx + 1 :]
        rows = []

        for r in data_rows:
            rec = {h: (r[i] if i < len(r) else "") for i, h in enumerate(headers)}
            # ignora linhas totalmente vazias
            if any(str(v).strip() for v in rec.values()):
                rows.append(rec)

        result["sheets"][ws.title] = {"headers": headers, "rows": rows}

    # garante JSON único
    limpar_json_anteriores()

    fname = f"dados_{centro.lower()}.json"
    path = JSON_DIR / fname
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
