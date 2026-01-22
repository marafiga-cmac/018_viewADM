"""Aba: 📈 Evolução.

Gráfico de linhas com a evolução mensal do faturamento por convênio.
"""

from __future__ import annotations

import altair as alt
import streamlit as st

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_evolucao_faturamento


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### 📈 Evolução do faturamento mensal por convênio")

    col_a, col_b = st.columns(2)
    with col_a:
        mes_ini = st.selectbox("Mês inicial", list(range(1, 13)), index=0, key="ev_mes_ini")
    with col_b:
        mes_fim = st.selectbox("Mês final", list(range(1, 13)), index=11, key="ev_mes_fim")

    if mes_ini > mes_fim:
        st.warning("O mês inicial não pode ser maior que o mês final.")
        st.stop()

    df_ev = build_df_evolucao_faturamento(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)
    if df_ev.empty:
        st.info("Sem dados no período selecionado.")
        st.stop()

    convenios = sorted(df_ev["Convenio"].unique().tolist())
    selecionados = st.multiselect(
        "Convênios (desmarque para retirar)",
        options=convenios,
        default=convenios,
        key="ev_convenios",
    )

    df_plot = df_ev[df_ev["Convenio"].isin(selecionados)].copy()
    if df_plot.empty:
        st.warning("Nenhum convênio selecionado.")
        st.stop()

    x_enc = alt.X("Competencia:O", title="Competência", sort=None)

    chart = (
        alt.Chart(df_plot)
        .mark_line(point=True)
        .encode(
            x=x_enc,
            y=alt.Y(
                "Faturamento:Q",
                title="Faturamento (R$)",
                axis=alt.Axis(
                    labelExpr="'R$ ' + replace(replace(replace(format(datum.value, ',.2f'), ',', 'X'), '.', ','), 'X', '.')"
                ),
            ),
            color=alt.Color("Convenio:N", title="Convênio"),
            tooltip=[
                alt.Tooltip("Convenio:N", title="Convênio"),
                alt.Tooltip("Mes:N", title="Mês"),
                alt.Tooltip("Faturamento (fmt):N", title="Faturado (R$)"),
            ],
        )
        .properties(height=480)
    )

    st.altair_chart(chart, use_container_width=True)

    with st.expander("Ver tabela (apoio)"):
        st.dataframe(df_plot[["Convenio", "Mes", "Faturamento"]].sort_values(["Convenio", "Mes"]), use_container_width=True)
