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


def sidebar_controls() -> str:
    """Retorna o centro médico selecionado no sidebar."""
    return st.sidebar.selectbox("Centro médico", list(CENTER_MAP.keys()))


def sidebar_auth_and_update(centro: str) -> None:
    """Renderiza upload do client_secret.json e botão de atualização."""
    uploaded = st.sidebar.file_uploader("Envie o client_secret.json", type="json")
    if uploaded:
        save_uploaded_client_secret(uploaded)
        st.sidebar.success("client_secret.json salvo na pasta .oauth_cache!")

    if st.sidebar.button("🔄 Atualizar dados"):
        if not CLIENT_SECRET_PATH.exists():
            st.sidebar.error("Envie o client_secret.json primeiro.")
            return

        try:
            creds = ensure_credentials()
            gc = gspread.authorize(creds)

            path = export_sheets_structured(gc, CENTER_MAP[centro], centro)
            st.session_state["json_export_path"] = str(path)

            # carrega o conteúdo em memória também
            try:
                st.session_state["json_data"] = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                st.session_state.pop("json_data", None)

            st.sidebar.success(f"JSON gerado e salvo: {path.name}")
        except Exception as e:
            st.sidebar.error(f"Erro ao atualizar dados: {e}")


def load_json_from_session_or_disk() -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """Carrega JSON (path e conteúdo) do session_state ou do disco."""
    # se ainda não temos caminho em sessão, tenta achar JSON na pasta ao abrir o app
    if "json_export_path" not in st.session_state:
        existing = get_existing_json_file()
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
