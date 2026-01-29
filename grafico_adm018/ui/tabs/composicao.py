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
from ...utils import PT_ABBR, format_currency_br, format_percent_br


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

    if not data:
        st.info("Nenhum JSON carregado. Atualize os dados no sidebar.")
        return

    meses = _month_labels()  # 12 labels

    # --- Faixa superior de filtros ---
    with st.container():
        c1, c2, = st.columns([1,1])

        with c1:
            ano_ref = int(st.session_state.get("ano_ref", ano_ref_default))
            st.session_state["ano_ref"] = ano_ref

            mi, mf = st.select_slider(
                "Período (mês até mês)",
                options=meses,
                value=(meses[0], meses[-1]),
                key="comp_periodo",
            )
            mes_ini = meses.index(mi) + 1
            mes_fim = meses.index(mf) + 1

        # filtro opcional (multi-select) se houver convênios
        convenio_sel: Optional[Sequence[str]] = None

        with c2:
            df_all = build_df_composicao(data, ano_ref, mes_ini, mes_fim)
            convenios = (
                sorted(df_all["Convenio"].dropna().unique().tolist()) if (not df_all.empty and "Convenio" in df_all.columns) else []
            )
            if enable_convenio_filter and convenios:
                convenio_sel = st.multiselect(
                    "Convênios (opcional)",
                    options=convenios,
                    default=[],
                    key="comp_convenios",
                )
                
    # --- aplica filtro de convênio ---
    df = df_all.copy()
    if convenio_sel:
        df = df[df["Convenio"].isin(convenio_sel)].copy()

    if df.empty:
        st.warning("Sem dados para o período/filtros selecionados.")
        return

    # --- KPIs ---
    fat_total = float(df["Faturado"].sum())
    pago_total = float(df["Pago"].sum())
    perdas_total = float(df["Perdas"].sum())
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
        glos_total = float(df["Glosado"].sum())
        imp_total = float(df["Imposto"].sum())
        inad_total = float(df["Inadimplencia"].sum())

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
        fig_donut.update_layout(
            title="Composição do Faturamento — Período Selecionado",
            margin=dict(l=10, r=10, t=50, b=10),
            legend=dict(orientation="h", y=-0.15),
        )
        st.plotly_chart(fig_donut, use_container_width=True)

        # Observação rápida (útil para auditoria):
        st.caption(f"Total do período (Faturado): {format_currency_br(fat_total)}")

    # Gráfico B: barras empilhadas
    with right:
        df_plot = df.copy()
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

        fig.update_layout(
            barmode="stack",
            title="Perdas por Convênio — Glosa + Imposto + Inadimplência",
            margin=dict(l=10, r=10, t=60, b=10),
            xaxis_title="Convênios",
            yaxis_title="Valor (R$)",
            legend=dict(orientation="h", y=1.12),
        )
        fig.update_yaxes(tickprefix="R$ ")

        st.plotly_chart(fig, use_container_width=True)
