"""Componentes de UI: sidebar (centro, upload client_secret, atualizar dados)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import gspread
import streamlit as st

from ..config import CENTER_MAP, CLIENT_SECRET_PATH
from ..google_auth import ensure_credentials, save_uploaded_client_secret
from ..sheets_export import export_sheets_structured
from ..storage import get_existing_json_file


def sidebar_controls() -> Tuple[int, str]:
    """Retorna o ano e o centro médico selecionados no sidebar."""
    anos = sorted(list(CENTER_MAP.keys()))
    ano = st.sidebar.selectbox("Ano de análise", anos, index=len(anos) - 1)
    
    centros = list(CENTER_MAP[ano].keys())
    centro = st.sidebar.selectbox("Centro médico", centros)
    
    return ano, centro


def sidebar_auth_and_update(ano: int, centro: str) -> None:
    """Renderiza upload do client_secret.json e botão de atualização."""
    uploaded = st.sidebar.file_uploader("Envie o client_secret.json", type="json")
    if uploaded:
        save_uploaded_client_secret(uploaded)
        st.sidebar.success("client_secret.json salvo na pasta .oauth_cache!")

    if st.sidebar.button("Atualizar dados"):
        if not CENTER_MAP[ano][centro]:
            st.sidebar.error("Dados indisponíveis para este centro neste ano.")
            return

        if not CLIENT_SECRET_PATH.exists():
            st.sidebar.error("Envie o client_secret.json primeiro.")
            return

        try:
            creds = ensure_credentials()
            gc = gspread.authorize(creds)

            path = export_sheets_structured(gc, CENTER_MAP[ano][centro], centro, ano)
            st.session_state["json_export_path"] = str(path)

            # carrega o conteúdo em memória também
            try:
                st.session_state["json_data"] = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                st.session_state.pop("json_data", None)

            st.sidebar.success(f"JSON gerado e salvo: {path.name}")
        except Exception as e:
            st.sidebar.error(f"Erro ao atualizar dados: {e}")


def load_json_from_session_or_disk(ano: int, centro: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Carrega JSON (path e conteúdo) do session_state ou do disco."""
    # Invalida cache da sessão se o arquivo carregado for de outro ano/centro
    jp = st.session_state.get("json_export_path")
    if jp:
        fname = Path(jp).name
        expected_fname = f"dados_{ano}_{centro.lower()}.json"
        if fname != expected_fname:
            st.session_state.pop("json_export_path", None)
            st.session_state.pop("json_data", None)

    # se ainda não temos caminho em sessão, tenta achar JSON na pasta
    if "json_export_path" not in st.session_state:
        existing = get_existing_json_file(ano=ano, centro=centro)
        if existing is not None:
            st.session_state["json_export_path"] = str(existing)
            try:
                st.session_state["json_data"] = json.loads(existing.read_text(encoding="utf-8"))
            except Exception:
                st.session_state.pop("json_data", None)

    jp = st.session_state.get("json_export_path")
    data = st.session_state.get("json_data")

    if jp and Path(jp).exists() and data is None:
        try:
            data = json.loads(Path(jp).read_text(encoding="utf-8"))
            st.session_state["json_data"] = data
        except Exception as e:
            st.error(f"Não foi possível ler o JSON em uso: {e}")
            data = None

    return jp, data
