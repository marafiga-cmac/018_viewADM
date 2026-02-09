"""Aba: Composição (Onde o dinheiro se perde).

Esta aba mostra, no período selecionado:
  - KPIs (Faturado, Pago, Perdas, % Perdas)
  - Donut: composição do faturamento (Pago, Inadimplente, Glosado, Imposto)
  - Barras empilhadas: perdas por convênio (Glosa, Imposto, Inadimplência)

Regras de cálculo ficam em builders.build_df_composicao (com fallbacks documentados).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ...builders import build_df_composicao
from ...config import CENTER_MAP, DEFAULT_ANO_REF
from ...utils import PT_ABBR, format_currency_br, format_percent_br, apply_plotly_standard_layout

# =========================
# Tema de cores (aba Composição)
# =========================
PRIMARY = "#2d8bba"
BG = "#032542"
BG2 = "#326084"

FONT_COLOR = "#FFFFFF"
GRID_COLOR = "rgba(255,255,255,0.10)"


def apply_plotly_theme(fig: go.Figure) -> go.Figure:
    """Aplica padrão visual (cores) nos gráficos desta aba."""
    fig.update_layout(
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        font=dict(color=FONT_COLOR),
        title=dict(font=dict(color=FONT_COLOR)),
        legend=dict(
            font=dict(color=FONT_COLOR),
            bgcolor="rgba(0,0,0,0)",
        ),
    )

    fig.update_xaxes(
        showgrid=False,
        zeroline=False,
        linecolor=GRID_COLOR,
        tickfont=dict(color=FONT_COLOR),
        title=dict(font=dict(color=FONT_COLOR)),
    )

    fig.update_yaxes(
        showgrid=True,
        gridcolor=GRID_COLOR,
        zeroline=False,
        linecolor=GRID_COLOR,
        tickfont=dict(color=FONT_COLOR),
        title=dict(font=dict(color=FONT_COLOR)),
    )

    return fig

def _month_labels() -> list[str]:
    """Retorna meses por nome (curto) conforme padrão do app."""
    # PT_ABBR tem ponto ("jan."); para UI, usamos "Jan", "Fev"...
    out = []
    for ab in PT_ABBR:
        ab = ab.replace(".", "")
        out.append(ab.capitalize())
    return out


def render_tab_composicao(
    data: Dict[str, Any],
    centro_default: str = "CMAC",
    ano_ref_default: int = DEFAULT_ANO_REF,
    enable_convenio_filter: bool = True,
) -> None:
    """Renderiza a aba Composição.

    Como integrar no app.py (exemplo):
        with tabs[idx]:
            render_tab_composicao(data, centro, ano_ref)

    A aba é autocontida: cria seus próprios filtros, mas tenta respeitar
    st.session_state["centro"] e st.session_state["ano_ref"] quando existirem.
    """
    st.markdown("### Composição")
    if not data:
        st.info("Nenhum JSON carregado. Atualize os dados no sidebar.")
        return

    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    # =========================
    # Linha 1 (100%): Período
    # =========================
    with st.container():
        mi, mf = st.select_slider(
            "Período",
            options=meses,
            value=(meses[0], meses[-1]),
            key="comp_periodo",
        )

    mes_ini = meses.index(mi) + 1
    mes_fim = meses.index(mf) + 1

    # monta df do período primeiro (pra saber quais convênios existem)
    df_comp = build_df_composicao(
        data,
        ano_ref_default,
        mes_ini,
        mes_fim,
    )

    # =========================
    # Linha 2 (100%): Convênios
    # =========================
    with st.container():
        convenios_all = (
            sorted(df_comp["Convenio"].dropna().unique().tolist())
            if "Convenio" in df_comp.columns
            else []
        )

        convenios_sel = st.multiselect(
            "Convênios",
            options=convenios_all,
            default=[],
            key="comp_convenios",
        )

    # aplica filtro (se selecionou convênios)
    if convenios_sel:
        df_comp = df_comp[df_comp["Convenio"].isin(convenios_sel)]

    # --- KPIs ---
    fat_total = float(df_comp["Faturado"].sum())
    pago_total = float(df_comp["Pago"].sum())
    perdas_total = float(df_comp["Perdas"].sum())
    perc_perdas = (perdas_total / fat_total * 100.0) if fat_total > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Faturado (R$)", format_currency_br(fat_total))
    k2.metric("Pago (R$)", format_currency_br(pago_total))
    k3.metric("Total de perdas (R$)", format_currency_br(perdas_total))
    k4.metric("% perdas sobre faturado", format_percent_br(perc_perdas))

    st.divider()

    # --- Gráficos ---
    left, right = st.columns([1.05, 1.95])

    # Gráfico A: donut
    with left:
        glos_total = float(df_comp["Glosado"].sum())
        imp_total = float(df_comp["Imposto"].sum())
        inad_total = float(df_comp["Inadimplencia"].sum())

        donut_labels = ["Pago", "Inadimplente", "Glosado", "Imposto"]
        donut_values = [pago_total, inad_total, glos_total, imp_total]

        fig_donut = go.Figure(
            data=[
                go.Pie(
                    labels=donut_labels,
                    values=donut_values,
                    hole=0.55,
                    sort=False,
                    textinfo="label+percent",
                    hovertemplate="%{label}<br>%{customdata}<br>%{percent}<extra></extra>",
                    customdata=[format_currency_br(v) for v in donut_values],
                )
            ]
        )
        apply_plotly_standard_layout(fig_donut, title="Composição do Faturamento", height=500)
        donut_colors = [PRIMARY, BG2, "rgba(45,139,186,0.55)", "rgba(50,96,132,0.75)"]

        fig_donut.update_traces(marker=dict(colors=donut_colors))

        # aplica tema geral (fundo, fonte, etc.)
        apply_plotly_theme(fig_donut)

        fig_donut.update_layout(
            title=dict(
                text="Composição do Faturamento",
                x=0.5,
                xanchor="center",
                y=0.99,
                yanchor="top",
            ),
            margin=dict(l=10, r=10, t=140, b=10),  # <-- AQUI: aumenta topo para empurrar o donut para baixo
            legend=dict(
            orientation="h",
            x=0.5,
            xanchor="center",
            y=-0.18,
            yanchor="top",
            ),
        )
        # (opcional) ajuste fino de margens/legenda do donut
        
        st.plotly_chart(fig_donut, use_container_width=True)

        # Observação rápida (útil para auditoria):
        st.caption(f"Total do período (Faturado): {format_currency_br(fat_total)}")

    # Gráfico B: barras empilhadas
    with right:
        df_plot = df_comp.copy()
        df_plot["Perdas"] = (df_plot["Glosado"] + df_plot["Imposto"] + df_plot["Inadimplencia"]).astype(float)
        df_plot = df_plot.sort_values("Perdas", ascending=False)
        df_plot["Perdas_%"] = df_plot.apply(
            lambda r: (r["Perdas"] / r["Faturado"] * 100.0) if r["Faturado"] > 0 else 0.0,
            axis=1,
        )

        fig = go.Figure()
        components = [
            ("Glosa", "Glosado"),
            ("Imposto", "Imposto"),
            ("Inadimplência", "Inadimplencia"),
        ]
        for label, col in components:
            # customdata por ponto:
            # 0 = componente (R$)
            # 1 = total perdas (R$)
            # 2 = % perdas / faturado
            # 3 = faturado (R$)
            customdata = list(
                zip(
                    df_plot[col].map(format_currency_br),
                    df_plot["Perdas"].map(format_currency_br),
                    df_plot["Perdas_%"].map(format_percent_br),
                    df_plot["Faturado"].map(format_currency_br),
                )
            )
            fig.add_trace(
                go.Bar(
                    name=label,
                    x=df_plot["Convenio"],
                    y=df_plot[col],
                    customdata=customdata,
                    hovertemplate=(
                        f"%{{x}}<br>\n"
                        f"{label}: %{{customdata[0]}}<br>\n"
                        "Total perdas: %{customdata[1]}<br>\n"
                        "% perdas / faturado: %{customdata[2]}<br>\n"
                        "Faturado: %{customdata[3]}<extra></extra>"
                    ),
                )
            )

        fig.update_layout(barmode="stack", xaxis_title="Convênios", yaxis_title="Valor (R$)")
        fig.update_yaxes(tickprefix="R$ ", tickformat=",.2f")
        apply_plotly_standard_layout(fig, title="Perdas por Convênio — Glosa + Imposto + Inadimplência", height=470)

        
        # define cores por componente (mantendo o padrão)
        COLOR_MAP = {
            "Glosa": PRIMARY,
            "Imposto": BG2,
            "Inadimplência": "rgba(45,139,186,0.55)",
        }

        for tr in fig.data:
            if tr.name in COLOR_MAP:
                tr.marker = dict(color=COLOR_MAP[tr.name])

        apply_plotly_theme(fig)

        # ajuste fino (mantém teu título/legenda como você quiser)
        fig.update_layout(
            title=dict(
                text="Perdas por Convênio",
                x=0.5,
                xanchor="center",
                y=0.90,
                yanchor="top",
                pad=dict(t=-30, b=30),  # <-- aumenta a distância do título para o gráfico (só para baixo)
            ),
            legend=dict(orientation="h", y=1.08),  # sobe a legenda um pouco pra não “invadir” a área do plot
            margin=dict(l=10, r=10, t=170, b=0),  # <-- cria “área” acima do plot; aumenta se precisar
        )

        st.plotly_chart(fig, use_container_width=True)

    st.markdown("")

    with st.expander("Tabela de apoio — Resumo do período", expanded=False):
        df_resumo = pd.DataFrame(
            {
                "Métrica": ["Faturado", "Pago", "Glosado", "Imposto", "Inadimplência", "Perdas", "% Perdas"],
                "Valor": [
                    format_currency_br(float(df_comp["Faturado"].sum())),
                    format_currency_br(float(df_comp["Pago"].sum())),
                    format_currency_br(float(df_comp["Glosado"].sum())),
                    format_currency_br(float(df_comp["Imposto"].sum())),
                    format_currency_br(float(df_comp["Inadimplencia"].sum())),
                    format_currency_br(float(df_comp["Perdas"].sum())),
                    format_percent_br((float(df_comp["Perdas"].sum()) / float(df_comp["Faturado"].sum()) * 100.0) if float(df_comp["Faturado"].sum()) > 0 else 0.0),
                ],
            }
        )
        st.dataframe(df_resumo, use_container_width=True, hide_index=True)

    with st.expander("Tabela de apoio — Perdas por convênio", expanded=False):
        df_tab = df_comp.copy()
        df_tab["Perdas"] = (df_tab["Glosado"] + df_tab["Imposto"] + df_tab["Inadimplencia"]).astype(float)
        df_tab["% Perdas"] = df_tab.apply(
            lambda r: (float(r["Perdas"]) / float(r["Faturado"]) * 100.0) if float(r["Faturado"]) > 0 else 0.0,
            axis=1,
        )

        # Ordena pelos maiores perdas
        df_tab = df_tab.sort_values("Perdas", ascending=False)

        # Formata para exibição
        df_view = df_tab[["Convenio", "Faturado", "Pago", "Glosado", "Imposto", "Inadimplencia", "Perdas", "% Perdas"]].copy()
        df_view = df_view.rename(
            columns={
                "Convenio": "Convênio",
                "Faturado": "Faturado (R$)",
                "Pago": "Pago (R$)",
                "Glosado": "Glosado (R$)",
                "Imposto": "Imposto (R$)",
                "Inadimplencia": "Inadimplência (R$)",
                "Perdas": "Perdas (R$)",
                "% Perdas": "% Perdas",
            }
        )

        money_cols = ["Faturado (R$)", "Pago (R$)", "Glosado (R$)", "Imposto (R$)", "Inadimplência (R$)", "Perdas (R$)"]
        for c in money_cols:
            df_view[c] = df_view[c].apply(lambda v: format_currency_br(float(v)))

        df_view["% Perdas"] = df_view["% Perdas"].apply(lambda v: format_percent_br(float(v)))

        st.dataframe(df_view, use_container_width=True, hide_index=True)