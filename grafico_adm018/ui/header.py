"""Componentes de UI: header (logo + título + centro)."""

from __future__ import annotations

import base64
from textwrap import dedent

import streamlit as st

from ..config import ASSETS_DIR, HEADER_TITLE, DEFAULT_ANO_REF


def render_header(centro: str, ano_ref: int = DEFAULT_ANO_REF) -> None:
    """Renderiza o cabeçalho do app (HTML/CSS)."""
    logo_path = ASSETS_DIR / "icone_bot.ico"
    logo_b64 = base64.b64encode(logo_path.read_bytes()).decode("utf-8")

    html_header = f"""
    <style>
      .header-container {{
        display:flex;
        align-items:flex-start;
        justify-content:space-between;
        background-color:#0b2a4a;
        padding: 14px 28px;
        border-bottom: 2px solid rgba(255,255,255,0.08);
        margin-bottom: 20px;
      }}
      .header-left {{
        display:flex;
        align-items:flex-start;
        gap: 14px;
      }}
      .header-logo img {{
        display:block;
        height: 150px;
        width: auto;
      }}
      .header-title {{
        font-size: 40px;
        font-weight: 700;
        color: white;
        line-height: 1.1;
        margin-top: 2px;
      }}
      .header-right {{
        text-align: right;
        color: white;
        font-size: 30px;
        font-weight: 600;
        margin-top: 2px;
      }}
      .header-right span {{
        display:block;
        font-size: 24px;
        font-weight: 800;
        margin-top: 2px;
      }}
    </style>

    <div class="header-container">
      <div class="header-left">
        <div class="header-logo">
          <img src="data:image/png;base64,{logo_b64}" />
        </div>
        <div class="header-title">{HEADER_TITLE}</div>
      </div>

      <div class="header-right">
        Centro Médico Adventista:
        <span>{centro}</span>
        <span class="header-ano">{ano_ref}</span>
      </div>
    </div>
    """

    st.markdown(dedent(html_header), unsafe_allow_html=True)
