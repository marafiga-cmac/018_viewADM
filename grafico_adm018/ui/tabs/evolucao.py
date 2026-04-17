"""Aba: 📈 Evolução.

Gráfico de linhas com a evolução mensal de métricas por convênio.
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_evolucao_metricas
from ...utils import apply_plotly_standard_layout


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("###  Evolução mensal por convênio")

    meses = [
        "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
        "Jul", "Ago", "Set", "Out", "Nov", "Dez"
    ]

    mi, mf = st.select_slider(
        "Período",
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
        "Glosa",
        "Glosa Mantida",
        "Imposto",
        "Inadimplência do Faturamento",
        "Inadimplência Recurso de Glosa",
    ]

    metrica = st.selectbox("Métrica", metricas, index=0, key="ev_metrica")

    df_m = df_all[df_all["Metrica"] == metrica].copy()
    df_plot = df_m.copy()

    # Ordena meses corretamente (mesmo com strings) e configura eixo X categórico
    ordem_mes = (
        df_plot[["Competencia", "Mes"]]
        .drop_duplicates()
        .sort_values("Competencia")
        .loc[:, "Mes"]
        .tolist()
    )

    df_plot = df_plot.sort_values(["Convenio", "Competencia"])

    fig = go.Figure()
    for conv in sorted(df_plot["Convenio"].unique().tolist()):
        dfi = df_plot[df_plot["Convenio"] == conv]
        fig.add_trace(
            go.Scatter(
                name=conv,
                x=dfi["Mes"],
                y=dfi["Valor"],
                mode="lines+markers",
                customdata=dfi["Valor (fmt)"],
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "Mês: %{x}<br>"
                    "Valor: %{customdata}"
                    "<extra></extra>"
                ),
                text=[conv] * len(dfi),
            )
        )

    n = len(ordem_mes)

    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=ordem_mes,
        title="Competência",
        range=[0, n - 1],   # ✅ remove o “espaço” nas pontas
    )
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.2f", title=f"{metrica} (R$)")
    apply_plotly_standard_layout(fig, title=f"Evolução — {metrica}", height=700)
    
    fig.update_layout(
        margin=dict(t=130),
        legend=dict(y=1.04),
        title=dict(pad=dict(b=12)),
    )

    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Tabela de Apoio"):
        st.dataframe(
            df_plot[["Convenio", "Mes", "Valor"]].sort_values(["Convenio", "Mes"]),
            use_container_width=True,
        )