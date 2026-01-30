"""Aba: 💰 Faturado X Pago.

Gráfico de barras agrupadas por convênio:
- Faturado (Total Faturamento)
- Pago (Total Pagamento de Remessas + Total Pagamento de Recurso)

Tooltip:
- Faturado, Pago, Gap e % pago sobre faturado
"""

from __future__ import annotations

import streamlit as st
import plotly.graph_objects as go

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_geral
from ...utils import format_currency_br, format_percent_br, apply_plotly_standard_layout


def _lighten_hex(hex_color: str, factor: float = 0.35) -> str:
    h = (hex_color or "#2d8bba").lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = int(r + (255 - r) * factor)
    g = int(g + (255 - g) * factor)
    b = int(b + (255 - b) * factor)
    return f"#{r:02x}{g:02x}{b:02x}"

def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### 💰 Faturado X Pago — Comparativo por convênio")

    meses = [
        "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
        "Jul", "Ago", "Set", "Out", "Nov", "Dez"
    ]

    mi, mf = st.select_slider(
        "Período ",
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
        "Convênios",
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

    # Ordena pelo faturado (mais "executivo" e consistente com outras abas)
    df_plot = df_plot.sort_values("Faturado", ascending=False)

    customdata = list(
        zip(
            df_plot["Faturado (fmt)"].tolist(),
            df_plot["Pago (fmt)"].tolist(),
            df_plot["Gap (fmt)"].tolist(),
            df_plot["% Pago (fmt)"].tolist(),
        )
    )

    primary = st.get_option("theme.primaryColor") or "#2d8bba"
    pago_color = _lighten_hex(primary, 0.35)  # ex: #76b3d2

    hover_tmpl = (
        "<b>%{x}</b><br>"
        "Faturado: %{customdata[0]}<br>"
        "Pago: %{customdata[1]}<br>"
        "Gap: %{customdata[2]}<br>"
        "% Pago/Faturado: %{customdata[3]}"
        "<extra></extra>"
    )
    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            name="Faturado",
            x=df_plot["Convenio"],
            y=df_plot["Faturado"],
            marker_color=primary,
            customdata=customdata,
            hovertemplate=hover_tmpl,
        )
    )

    fig.add_trace(
        go.Bar(
            name="Pago",
            x=df_plot["Convenio"],
            y=df_plot["Pago"],
            marker_color=pago_color,
            customdata=customdata,
            hovertemplate=hover_tmpl,
        )
    )


    fig.update_layout(barmode="group")
    fig.update_traces(marker_line_width=0)
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.2f")
    apply_plotly_standard_layout(fig, title="Faturado x Pago", height=420)
    fig.update_layout(
        title=dict(y=0.96),  # empurra título pra cima
        margin=dict(t=108),  # mais “respiro” no topo
        legend=dict(y=1.10), # sobe a legenda (afasta do título)
    )

    st.plotly_chart(fig, use_container_width=True)

    with st.expander("Tabela de Apoio"):
        st.dataframe(
            df_plot[["Convenio", "Faturado", "Pago", "Gap", "% Pago sobre Faturado"]].sort_values("Faturado", ascending=False),
            use_container_width=True,
        )
