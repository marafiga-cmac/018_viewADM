"""Aba: 💰 Faturado X Pago.

Gráfico de barras agrupadas por convênio:
- Faturado (Total Faturamento)
- Pago (Total Pagamento de Remessas + Total Pagamento de Recurso)

Tooltip:
- Faturado, Pago, Gap e % pago sobre faturado
"""

from __future__ import annotations

import altair as alt
import streamlit as st

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_geral
from ...utils import format_currency_br, format_percent_br


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### 💰 Faturado X Pago — Comparativo por convênio")

    meses = [
        "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
        "Jul", "Ago", "Set", "Out", "Nov", "Dez"
    ]

    mi, mf = st.select_slider(
        "Período (mês até mês)",
        options=meses,
        value=(meses[0], meses[-1]),
        key="fxp_periodo",
    )

    mes_ini = meses.index(mi) + 1
    mes_fim = meses.index(mf) + 1

    st.caption(f"Período selecionado: **{mi} → {mf}** ({ano_ref})")

    df_g = build_df_geral(
        data=data,
        ano_ref=ano_ref,
        mes_ini=mes_ini,
        mes_fim=mes_fim,
    )
    if df_g.empty:
        st.info("Sem dados no período selecionado.")
        st.stop()

    convenios = sorted(df_g["Convenio"].unique().tolist())
    selecionados = st.multiselect(
        "Convênios (desmarque para retirar)",
        options=convenios,
        default=convenios,
        key="fxp_convenios",
    )
    
    df_plot = df_g[df_g["Convenio"].isin(selecionados)].copy()
    if df_plot.empty:
        st.warning("Nenhum convênio selecionado.")
        st.stop()

    # ====== DEFINA AQUI O QUE É “PAGO” ======
    df_plot["Pago"] = df_plot["Total Pagamento de Remessas"] + df_plot["Total Pagamento de Recurso"]
    df_plot["Faturado"] = df_plot["Total Faturamento"]

    df_plot["Gap"] = df_plot["Faturado"] - df_plot["Pago"]
    df_plot["% Pago sobre Faturado"] = df_plot.apply(
        lambda r: (float(r["Pago"]) / float(r["Faturado"]) * 100.0) if float(r["Faturado"]) else 0.0,
        axis=1,
    )

    df_plot["Faturado (fmt)"] = df_plot["Faturado"].apply(format_currency_br)
    df_plot["Pago (fmt)"] = df_plot["Pago"].apply(format_currency_br)
    df_plot["Gap (fmt)"] = df_plot["Gap"].apply(format_currency_br)
    df_plot["% Pago (fmt)"] = df_plot["% Pago sobre Faturado"].apply(format_percent_br)

    df_long = df_plot.melt(
        id_vars=["Convenio", "Faturado (fmt)", "Pago (fmt)", "Gap (fmt)", "% Pago (fmt)"],
        value_vars=["Faturado", "Pago"],
        var_name="Tipo",
        value_name="Valor",
    )

    chart = (
        alt.Chart(df_long)
        .mark_bar()
        .encode(
            x=alt.X("Convenio:N", title="Convênios", sort="-y"),
            xOffset=alt.XOffset("Tipo:N"),
            y=alt.Y("Valor:Q", title="Valores (R$)"),
            color=alt.Color("Tipo:N", title=""),
            tooltip=[
                alt.Tooltip("Convenio:N", title="Convênio"),
                alt.Tooltip("Faturado (fmt):N", title="Faturado (R$)"),
                alt.Tooltip("Pago (fmt):N", title="Pago (R$)"),
                alt.Tooltip("Gap (fmt):N", title="Diferença (Gap)"),
                alt.Tooltip("% Pago (fmt):N", title="% Pago/Faturado"),
            ],
        )
        .properties(height=420)
    )

    st.altair_chart(chart, use_container_width=True)

    with st.expander("Ver tabela de cálculo (Faturado, Pago, Gap, %)"):
        st.dataframe(
            df_plot[["Convenio", "Faturado", "Pago", "Gap", "% Pago sobre Faturado"]].sort_values("Faturado", ascending=False),
            use_container_width=True,
        )
