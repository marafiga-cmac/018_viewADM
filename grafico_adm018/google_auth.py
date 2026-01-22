"""Autenticação Google (OAuth).

Responsável por:
- salvar o client_secret.json enviado no sidebar
- carregar/refresh token.json
- abrir fluxo de OAuth quando necessário
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from .config import SCOPES, CLIENT_SECRET_PATH, TOKEN_PATH


def save_uploaded_client_secret(uploaded) -> Path:
    """Salva o client_secret.json enviado via upload na pasta .oauth_cache."""
    data = uploaded.read()
    CLIENT_SECRET_PATH.write_bytes(data)
    return CLIENT_SECRET_PATH


def ensure_credentials() -> Credentials:
    """Garante credenciais válidas, reutilizando token salvo em disco."""
    creds: Optional[Credentials] = None

    # 1) tenta carregar token existente
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        except Exception:
            creds = None

    # 2) se expirado, tenta refresh
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            creds = None

    # 3) se ainda inválido, abre fluxo de OAuth
    if not creds or not creds.valid:
        if not CLIENT_SECRET_PATH.exists():
            raise FileNotFoundError("client_secret.json não encontrado. Envie pelo sidebar.")

        flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return creds
