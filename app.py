"""Entry point do Streamlit.

Rode com:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from grafico_adm018.config import APP_TITLE, ASSETS_DIR, DEFAULT_ANO_REF
from grafico_adm018.ui.header import render_header
from grafico_adm018.ui.sidebar import (
    sidebar_controls,
    sidebar_auth_and_update,
    load_json_from_session_or_disk,
)
from grafico_adm018.ui.tabs import visao_mensal, gerais, faturado_x_pago, evolucao, composicao, eficiencia_financeira, curva_abc_convenios


def main() -> None:
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon=str(ASSETS_DIR / "icone_bot.ico"),
        layout="wide",
    )

    # Sidebar
    centro = sidebar_controls()
    sidebar_auth_and_update(centro)

    # Header
    render_header(centro=centro, ano_ref=DEFAULT_ANO_REF)

    # Carregar JSON
    jp, data = load_json_from_session_or_disk()
    if not jp or data is None:
        st.warning(
            "Nenhum arquivo JSON válido foi encontrado na pasta de dados.\n\n"
            "Use a barra lateral para selecionar o **Centro médico**, "
            "enviar o **client_secret.json** e clicar em **'🔄 Atualizar dados'** "
            "para gerar o primeiro JSON."
        )
        return

    # Tabs
    vis_tabs = st.tabs(["📅 Visão mensal", "📊 Gerais", "💰 Faturado X Pago", "📈 Evolução", "Composição","⚡ Eficiência Financeira", "🏆 Curva ABC de Convênios"])
    with vis_tabs[0]:
        visao_mensal.render(data=data, ano_ref=DEFAULT_ANO_REF)
    with vis_tabs[1]:
        gerais.render(data=data, ano_ref=DEFAULT_ANO_REF)
    with vis_tabs[2]:
        faturado_x_pago.render(data=data, ano_ref=DEFAULT_ANO_REF)
    with vis_tabs[3]:
        evolucao.render(data=data, ano_ref=DEFAULT_ANO_REF)
    with vis_tabs[4]:
        composicao.render_tab_composicao(data, ano_ref_default=DEFAULT_ANO_REF)
    with vis_tabs[5]:
        eficiencia_financeira.render(data=data, ano_ref=DEFAULT_ANO_REF, centro=centro)
    with vis_tabs[6]:
        curva_abc_convenios.render(data=data, ano_ref=DEFAULT_ANO_REF)

if __name__ == "__main__":
    main()
