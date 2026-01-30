"""Aba: 📊 Gerais.

- calcula totais por convênio no período
- permite retirar convênios do gráfico
- mostra gráficos de barra com tooltip (valor + % do gráfico)
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_geral
from ...utils import format_currency_br, format_percent_br, apply_plotly_standard_layout


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### Geral")

    # Barra de período (mês até mês)
    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    mi, mf = st.select_slider(
        "Período",
        options=meses,
        value=(meses[0], meses[-1]),
        key="gerais_periodo",
    )

    mes_ini = meses.index(mi) + 1
    mes_fim = meses.index(mf) + 1

    # ✅ monta df_g ANTES de usar
    df_g = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)

    if df_g.empty:
        st.info("Sem dados no período selecionado.")
        st.stop()

    # ✅ multiselect baseado no df_g
    convenios = sorted(df_g["Convenio"].unique().tolist())
    selecionados = st.multiselect(
        "Convênios",
        options=convenios,
        default=convenios,
        key="gerais_convenios",
    )

    # ✅ cria df_plot
    df_plot = df_g[df_g["Convenio"].isin(selecionados)].copy()
    if df_plot.empty:
        st.warning("Nenhum convênio selecionado.")
        st.stop()

    # colunas formatadas pra tooltip (R$)
    for col in df_plot.columns:
        if col != "Convenio":
            df_plot[col + " (fmt)"] = df_plot[col].apply(format_currency_br)

    def graf_bar(titulo: str, col_valor: str) -> None:
        PRIMARY_COLOR = "#2d8bba"
        SECONDARY_BG = "#326084"

        df_tmp = df_plot[["Convenio", col_valor]].copy()
        total = float(df_tmp[col_valor].sum())
        df_tmp["Percentual"] = (df_tmp[col_valor] / total) * 100.0 if total > 0 else 0.0

        # tooltip: R$ + %
        df_tmp["Valor_fmt"] = df_tmp[col_valor].apply(format_currency_br)
        df_tmp["Pct_fmt"] = df_tmp["Percentual"].apply(format_percent_br)

        # ordenar (maior -> menor)
        df_tmp = df_tmp.sort_values(col_valor, ascending=False)

        fig = go.Figure()

        fig.add_trace(
            go.Bar(
                x=df_tmp["Convenio"],
                y=df_tmp[col_valor],
                marker=dict(color=PRIMARY_COLOR),
                customdata=list(zip(df_tmp["Valor_fmt"], df_tmp["Pct_fmt"])),
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Valor: %{customdata[0]}<br>"
                    "% do gráfico: %{customdata[1]}"
                    "<extra></extra>"
                ),
            )
        )

        fig.update_layout(
            title=dict(text=titulo, x=0.0, xanchor="left"),
            xaxis_title="Convênio",
            yaxis_title="",
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=20, r=20, t=60, b=40),
        )

        # Eixo Y em reais (formato BR)
        fig.update_yaxes(
            tickprefix="R$ ",
            tickformat=",.2f",
            gridcolor=SECONDARY_BG,
            zerolinecolor=SECONDARY_BG,
        )
        fig.update_xaxes(showgrid=False)

        # aplica seu padrão de layout (se já padroniza fontes/cores/etc.)
        fig = apply_plotly_standard_layout(fig)

        st.plotly_chart(fig, use_container_width=True)


    c1, c2 = st.columns(2)
    with c1:
        graf_bar("Total Faturamento", "Total Faturamento")
        graf_bar("Total Pagamento de Remessas", "Total Pagamento de Remessas")
        graf_bar("Total Pagamento de Recurso", "Total Pagamento de Recurso")

    with c2:
        graf_bar("Total Glosa Mantida", "Total Glosa Mantida")
        graf_bar("Total Imposto", "Total Imposto")
        graf_bar("Total Inadimplência do Faturamento", "Total Inadimplência do Faturamento")

    sp1, mid, sp2 = st.columns([1, 4, 1])
    with mid:
        graf_bar("Total Inadimplência Recurso de Glosa", "Total Inadimplência Recurso de Glosa")