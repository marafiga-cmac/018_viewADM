"""Aba: 📊 Gerais.

- calcula totais por convênio no período
- permite retirar convênios do gráfico
- mostra gráficos de barra com tooltip (valor + % do gráfico)
"""

from __future__ import annotations

import altair as alt
import streamlit as st

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_geral
from ...utils import format_currency_br, format_percent_br


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### Geral")

    st.markdown(
        """
        <style>
        /* Faz as COLUNAS (não os spacers) ocuparem a largura igualmente */
        div[data-testid="column"] {
            width: 100% !important;
            flex: 1 1 0% !important;
        }

        /* Selectbox 100% dentro da coluna */
        div[data-testid="stSelectbox"],
        div[data-testid="stSelectbox"] > div,
        div[data-testid="stSelectbox"] div[data-baseweb="select"],
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            width: 100% !important;
            max-width: 100% !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    col_a, col_b = st.columns(2)
    with col_a:
        mes_ini = st.selectbox("Mês inicial", list(range(1, 13)), index=0, key="gerais_mes_ini")
    with col_b:
        mes_fim = st.selectbox("Mês final", list(range(1, 13)), index=11, key="gerais_mes_fim")

    if mes_ini > mes_fim:
        st.warning("O mês inicial não pode ser maior que o mês final.")
        st.stop()

    df_g = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)

    if df_g.empty:
        st.info("Sem dados no período selecionado.")
        st.stop()

    convenios = sorted(df_g["Convenio"].unique().tolist())
    selecionados = st.multiselect(
        "Convênios (desmarque para retirar)",
        options=convenios,
        default=convenios,
        key="gerais_convenios",
    )

    df_plot = df_g[df_g["Convenio"].isin(selecionados)].copy()
    if df_plot.empty:
        st.warning("Nenhum convênio selecionado.")
        st.stop()

    # colunas formatadas pra tooltip
    for col in df_plot.columns:
        if col != "Convenio":
            df_plot[col + " (fmt)"] = df_plot[col].apply(format_currency_br)

    def graf_bar(titulo: str, col_valor: str):
        df_tmp = df_plot[["Convenio", col_valor, f"{col_valor} (fmt)"]].copy()
        total = float(df_tmp[col_valor].sum())
        df_tmp["Percentual"] = (df_tmp[col_valor] / total) * 100.0 if total > 0 else 0.0
        df_tmp["Percentual (fmt)"] = df_tmp["Percentual"].apply(format_percent_br)

        chart = (
            alt.Chart(df_tmp)
            .mark_bar()
            .encode(
                x=alt.X("Convenio:N", sort="-y", title="Convênio"),
                y=alt.Y(
                    f"{col_valor}:Q",
                    title=None,
                    axis=alt.Axis(
                        labelExpr="'R$ ' + replace(replace(replace(format(datum.value, ',.2f'), ',', 'X'), '.', ','), 'X', '.')"
                    ),
                ),
                tooltip=[
                    alt.Tooltip("Convenio:N", title="Convênio"),
                    alt.Tooltip(f"{col_valor} (fmt):N", title="Valor"),
                    alt.Tooltip("Percentual (fmt):N", title="% do gráfico"),
                ],
            )
            .properties(height=350, title=alt.TitleParams(text=titulo, anchor="start", align="left", fontSize=25))
        )

        st.altair_chart(chart, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        graf_bar("Total Faturamento", "Total Faturamento")
        graf_bar("Total Pagamento de Remessas", "Total Pagamento de Remessas")
        graf_bar("Total Pagamento de Recurso", "Total Pagamento de Recurso")

    with c2:
        graf_bar("Total Glosa Mantida", "Total Glosa Mantida")
        graf_bar("Total Imposto", "Total Imposto")
        graf_bar("Total Inadimplência do Faturamento", "Total Inadimplência do Faturamento")

    sp1, mid, sp2 = st.columns([1, 2, 1])
    with mid:
        graf_bar("Total Inadimplência Recurso de Glosa", "Total Inadimplência Recurso de Glosa")
