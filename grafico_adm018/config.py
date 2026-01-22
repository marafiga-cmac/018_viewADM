"""Configurações centrais do app.

Edite aqui quando quiser:
- acrescentar/remover Centros Médicos (IDs do Google Sheets)
- acrescentar/remover abas ignoradas
- trocar ano de referência padrão
- alterar pastas (assets, cache, json)
"""

from __future__ import annotations

from pathlib import Path

# Escopos OAuth usados pelo app
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

# Diretórios do projeto
APP_DIR = Path(".").resolve()

ASSETS_DIR = APP_DIR / "assets"

# Pasta para cache do OAuth (client_secret + token)
CACHE_DIR = APP_DIR / ".oauth_cache"
CACHE_DIR.mkdir(exist_ok=True)

CLIENT_SECRET_PATH = CACHE_DIR / "client_secret.json"
TOKEN_PATH = CACHE_DIR / "token.json"

# Pasta onde ficará SEMPRE o JSON em vigor
JSON_DIR = APP_DIR / "json_data"
JSON_DIR.mkdir(exist_ok=True)

# Centros médicos (IDs do Google Sheets)
CENTER_MAP = {
    "CMAC": "1d6JCsv9LDYORig-951yzHo1qiwqnvpQD2TI3v8as7_8",
    "CMAP": "1GSDhVvYCyiQ4DYu9a00eTuzSCWvP3FY7nF4nRT2ual4",
}

# Abas da planilha que serão ignoradas
EXCLUDED_TABS = {
    "Emissão NF",
    "Dashboard",
    "Resumo",
    "Orientações Gerais",
    "Visão geral de pagamentos 2025",
    "Visão geral de R. Glosas 2025",
    "Dashboard - Recurso de glosa",
    "Global Curitiba",
    "Eletrosul",
    "Percentual de glosas",
    "Santa Casa",
    "Cabergs",
}

# Ano de referência padrão (o seu app estava fixo em 2025)
DEFAULT_ANO_REF = 2025

# Ícone e textos de cabeçalho (fácil de trocar)
APP_TITLE = "Gráfico Administrativo 018"
HEADER_TITLE = "Painel Financeiro Convênios"
HEADER_BG_COLOR = "#0b2a4a"
