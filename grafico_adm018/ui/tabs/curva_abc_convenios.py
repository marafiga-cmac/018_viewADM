"""
Aba: Curva ABC de Convênios (Pareto)

Objetivo:
- Analisar concentração do faturamento por convênio (Classe A/B/C)
- Exibir gráfico Pareto: Barras (R$) + Linha (% acumulado)
- KPIs e tabela de apoio

Regras:
- Classe A: acumulado até 80%
- Classe B: >80% até 95%
- Classe C: >95%

Observação:
- Centro médico NÃO é escolhido nesta aba (usa o centro já carregado no app / sidebar)
- Reutiliza build_df_geral (totais por convênio no período)
- Trata cenário de faturamento total = 0 sem quebrar
"""

from __future__ import annotations

import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from ...config import DEFAULT_ANO_REF
from ...builders import build_df_geral
from ...utils import format_currency_br, format_percent_br, apply_plotly_standard_layout


# Meses por nome (abreviações PT)
MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def _classificar_abc(pct_acum: float) -> str:
    """Classificação ABC baseada no percentual acumulado (0-100)."""
    if pct_acum <= 80.0:
        return "A"
    if pct_acum <= 95.0:
        return "B"
    return "C"


def render(data, ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### Curva ABC de Convênios — Distribuição do Faturamento")

    # ----------------------------
    # Centro médico vem do contexto do app (sidebar)
    # ----------------------------
    centro = (data or {}).get("centro")
    if not centro:
        st.error("Centro médico não identificado. Selecione o centro no menu lateral e atualize os dados.")
        return

    # ----------------------------
    # Filtros no topo (largura total)
    # ----------------------------

    st.markdown("**Período**")
    mi, mf = st.select_slider(
        "Mês inicial",
        options=MESES,
        value=(MESES[0], MESES[-1]),
        key="abc_periodo",
    )

    mes_ini = MESES.index(mi) + 1
    mes_fim = MESES.index(mf) + 1

    # ----------------------------
    # Base: totais por convênio no período (reutiliza regra existente)
    # ----------------------------
    df_g = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)

    if df_g.empty or "Total Faturamento" not in df_g.columns:
        st.info("Sem dados de faturamento no período selecionado.")
        return

    # (Opcional) filtro de convênios (multi-select)
    convenios_all = sorted(df_g["Convenio"].dropna().unique().tolist())
    selecionados = st.multiselect(
        "Convênios",
        options=convenios_all,
        default=convenios_all,
        key="abc_convenios",
    )

    df_base = df_g[df_g["Convenio"].isin(selecionados)].copy()

    if df_base.empty:
        st.warning("Nenhum convênio selecionado para análise.")
        return

    # ----------------------------
    # Cálculo Curva ABC (Pareto)
    # ----------------------------
    df_abc = (
        df_base[["Convenio", "Total Faturamento"]]
        .groupby("Convenio", as_index=False)["Total Faturamento"]
        .sum()
        .rename(columns={"Total Faturamento": "Faturamento"})
    )

    total = float(df_abc["Faturamento"].sum())

    # cenário crítico: total = 0 (não quebrar)
    if total <= 0:
        st.info("Dados indisponíveis: o faturamento total do período selecionado é **R$ 0,00**.")
        return

    df_abc = df_abc.sort_values("Faturamento", ascending=False).reset_index(drop=True)
    df_abc["% sobre o total"] = (df_abc["Faturamento"] / total) * 100.0
    df_abc["% acumulado"] = df_abc["% sobre o total"].cumsum()
    df_abc["Classe ABC"] = df_abc["% acumulado"].apply(_classificar_abc)

    # colunas formatadas (pt-BR)
    df_abc["Faturamento (fmt)"] = df_abc["Faturamento"].apply(format_currency_br)
    df_abc["% sobre o total (fmt)"] = df_abc["% sobre o total"].apply(format_percent_br)
    df_abc["% acumulado (fmt)"] = df_abc["% acumulado"].apply(format_percent_br)

    # ----------------------------
    # KPIs
    # ----------------------------
    qt_total = int(df_abc.shape[0])
    qt_a = int((df_abc["Classe ABC"] == "A").sum())
    qt_b = int((df_abc["Classe ABC"] == "B").sum())
    qt_c = int((df_abc["Classe ABC"] == "C").sum())

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Faturamento total", format_currency_br(total))
    k2.metric("Convênios", f"{qt_total}")
    k3.metric("Classe A", f"{qt_a}")
    k4.metric("Classe B", f"{qt_b}")
    k5.metric("Classe C", f"{qt_c}")

    st.markdown("<hr style='margin: 0.5rem 0 1rem 0;'>", unsafe_allow_html=True)
    # ----------------------------
    # Gráfico Pareto (Plotly) - Barras + Linha (% acumulado)
    # ----------------------------
    # Cores por classe (A destaque, B intermediária, C neutra)
    # Se você tiver paleta padrão do projeto, pode trocar aqui.
    color_map = {"A": "#1f77b4", "B": "#ff7f0e", "C": "#9aa0a6"}
    bar_colors = df_abc["Classe ABC"].map(color_map).fillna("#9aa0a6").tolist()

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    # Barras (R$)
    fig.add_trace(
        go.Bar(
            x=df_abc["Convenio"],
            y=df_abc["Faturamento"],
            marker_color=bar_colors,
            name="Faturamento (R$)",
            customdata=list(
                zip(
                    df_abc["Faturamento (fmt)"],
                    df_abc["% sobre o total (fmt)"],
                    df_abc["% acumulado (fmt)"],
                    df_abc["Classe ABC"],
                )
            ),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Faturamento: %{customdata[0]}<br>"
                "% sobre o total: %{customdata[1]}<br>"
                "% acumulado: %{customdata[2]}<br>"
                "Classe: %{customdata[3]}<extra></extra>"
            ),
        ),
        secondary_y=False,
    )

    # Linha (% acumulado)
    fig.add_trace(
        go.Scatter(
            x=df_abc["Convenio"],
            y=df_abc["% acumulado"],
            mode="lines+markers",
            name="% acumulado",
            hovertemplate="<b>%{x}</b><br>% acumulado: %{y:.2f}%<extra></extra>",
        ),
        secondary_y=True,
    )

    fig.update_layout(
        title=dict(
            text="Curva ABC de Convênios",
            y=1,
            yanchor="top",
        ),
        xaxis_title="Convênios",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="left",
            x=0,
        ),
        margin=dict(l=10, r=10, t=80, b=10),
        bargap=0.30,
    )

    fig.update_yaxes(
        title_text="Valor faturado (R$)",
        secondary_y=False,
        rangemode="tozero",
    )

    fig.update_yaxes(
        title_text="% acumulado",
        secondary_y=True,
        range=[0, 105],
        ticksuffix="%",
    )
    apply_plotly_standard_layout(fig, title="Curva ABC de Convênios", height=550)
    st.plotly_chart(fig, use_container_width=True)

    # ----------------------------
    # Tabela de apoio
    # ----------------------------
    with st.expander("Tabela de apoio", expanded=False):

        df_table = df_abc[
            ["Convenio", "Faturamento (fmt)", "% sobre o total (fmt)", "% acumulado (fmt)", "Classe ABC"]
        ].copy()

        df_table = df_table.rename(
            columns={
                "Convenio": "Convênio",
                "Faturamento (fmt)": "Faturamento (R$)",
                "% sobre o total (fmt)": "% sobre o total",
                "% acumulado (fmt)": "% acumulado",
            }
        )

        st.dataframe(df_table, use_container_width=True, hide_index=True)
