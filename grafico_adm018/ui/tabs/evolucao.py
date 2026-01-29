"""Aba: 📈 Evolução.

Gráfico de linhas com a evolução mensal de métricas por convênio.
"""

from __future__ import annotations

import altair as alt
import streamlit as st

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_evolucao_metricas


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### 📈 Evolução mensal por convênio")

    meses = [
        "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
        "Jul", "Ago", "Set", "Out", "Nov", "Dez"
    ]

    mi, mf = st.select_slider(
        "Período (mês até mês)",
        options=meses,
        value=(meses[0], meses[-1]),
        key="ev_periodo",
    )

    mes_ini = meses.index(mi) + 1
    mes_fim = meses.index(mf) + 1

    st.caption(f"Período selecionado: **{mi} → {mf}** ({ano_ref})")

    df_all = build_df_evolucao_metricas(
        data=data,
        ano_ref=ano_ref,
        mes_ini=mes_ini,
        mes_fim=mes_fim,
    )
    if df_all.empty:
        st.info("Sem dados no período selecionado.")
        st.stop()

    metricas = [
        "Faturamento",
        "Pagamento de Remessas",
        "Pagamento de Recurso",
        "Glosa Mantida",
        "Imposto",
        "Inadimplência do Faturamento",
        "Inadimplência Recurso de Glosa",
    ]

    metrica = st.selectbox("Métrica", metricas, index=0, key="ev_metrica")

    df_m = df_all[df_all["Metrica"] == metrica].copy()
    convenios = sorted(df_m["Convenio"].unique().tolist())

    selecionados = st.multiselect(
        "Convênios (desmarque para retirar)",
        options=convenios,
        default=convenios,
        key="ev_convenios",
    )

    df_plot = df_m[df_m["Convenio"].isin(selecionados)].copy()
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
                "Valor:Q",
                title=f"{metrica} (R$)",
                axis=alt.Axis(
                    labelExpr="'R$ ' + replace(replace(replace(format(datum.value, ',.2f'), ',', 'X'), '.', ','), 'X', '.')"
                ),
            ),
            color=alt.Color("Convenio:N", title="Convênio"),
            tooltip=[
                alt.Tooltip("Convenio:N", title="Convênio"),
                alt.Tooltip("Mes:N", title="Mês"),
                alt.Tooltip("Valor (fmt):N", title=f"{metrica} (R$)"),
            ],
        )
        .properties(height=480)
    )

    st.altair_chart(chart, use_container_width=True)

    with st.expander("Ver tabela (apoio)"):
        st.dataframe(
            df_plot[["Convenio", "Mes", "Valor"]].sort_values(["Convenio", "Mes"]),
            use_container_width=True,
        )
