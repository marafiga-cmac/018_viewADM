"""
Aba: ⚡ Eficiência Financeira

Objetivo:
Exibir métricas executivas para comparar convênios por:
- Taxa de recebimento (%)
- Taxa de glosa (%) (se existir)
- Impacto do imposto (R$ e % do faturado) (se existir)

Filtros no topo:
- Período (mês até mês) em formato de BARRA (select_slider) igual a aba Composição
- (Opcional) Convênios (multi-select)

Observação:
- Centro médico NÃO é selecionado aqui. Ele é definido no sidebar do app (carrega um JSON diferente).
"""

from __future__ import annotations

from typing import Any, Dict, Tuple, Optional, Sequence

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ...builders import build_df_geral
from ...config import DEFAULT_ANO_REF, EXCLUDED_TABS
from ...utils import (
    PT_ABBR,
    find_col_name,
    make_accepted_refs,
    norm_ref,
    to_number,
    format_currency_br,
    format_percent_br,
    apply_plotly_standard_layout,
)

def _lighten_hex(hex_color: str, factor: float = 0.35) -> str:
    h = (hex_color or "#2d8bba").lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = int(r + (255 - r) * factor)
    g = int(g + (255 - g) * factor)
    b = int(b + (255 - b) * factor)
    return f"#{r:02x}{g:02x}{b:02x}"

def _month_labels() -> list[str]:
    """
    Meses por nome curto, padrão do app (igual Composição):
    PT_ABBR vem como "jan.", "fev."... aqui vira "Jan", "Fev"...
    """
    out = []
    for ab in PT_ABBR:
        out.append(ab.replace(".", "").capitalize())
    return out


def _safe_pct(num: float, den: float) -> float:
    """Evita divisão por zero."""
    den = float(den or 0.0)
    num = float(num or 0.0)
    return (num / den * 100.0) if den else 0.0


def _scan_totals_glosado(
    data: Dict[str, Any],
    ano_ref: int,
    mes_ini: int,
    mes_fim: int,
) -> Tuple[Dict[str, float], bool]:
    """
    Fallback para somar Glosado (R$) por convênio no período.

    Procura colunas equivalentes:
    - "Valor glosado"
    - "Glosa"
    - "Valor glosa"

    Se nenhuma aba tiver coluna de glosa, retorna available=False.
    """
    accepted_refs = make_accepted_refs(ano_ref, mes_ini, ano_ref, mes_fim)
    sheets = (data.get("sheets") or {})

    totals: Dict[str, float] = {}
    any_glosa_col = False

    for aba, content in sheets.items():
        if aba in EXCLUDED_TABS:
            continue

        headers = content.get("headers") or []
        rows = content.get("rows") or []
        if not headers or not rows:
            continue

        cref = find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
        cglo = find_col_name(headers, ["Valor glosado", "Glosa", "Valor glosa"])

        if cglo:
            any_glosa_col = True

        tglo = 0.0
        for r in rows:
            if cref and norm_ref(r.get(cref)) not in accepted_refs:
                continue
            tglo += to_number(r.get(cglo)) if cglo else 0.0

        if tglo:
            totals[aba] = totals.get(aba, 0.0) + tglo

    return totals, any_glosa_col


def _scan_has_imposto_column(data: Dict[str, Any]) -> bool:
    """Detecta se existe alguma coluna equivalente de imposto no dataset."""
    sheets = (data.get("sheets") or {})
    for aba, content in sheets.items():
        if aba in EXCLUDED_TABS:
            continue
        headers = content.get("headers") or []
        if not headers:
            continue
        cimp = find_col_name(headers, ["Imposto", "Impostos"])
        if cimp:
            return True
    return False


def _barh_chart_percent(
    df: pd.DataFrame,
    y_col: str,
    x_col: str,
    title: str,
    hover_lines: list[str],
    marker_color: str,
) -> go.Figure:
    """
    Gráfico de barras horizontais (%), com hover rico.
    hover_lines: lista de strings já prontas (uma por linha do hovertemplate).
    """
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df[x_col],
            y=df[y_col],
            orientation="h",
            marker_color=marker_color,
            hovertemplate="<br>".join(hover_lines) + "<extra></extra>",
        )
    )
    fig.update_layout(
        title=title,
        height=max(420, 26 * len(df)),
        margin=dict(l=10, r=10, t=60, b=10),
        xaxis_title="%",
        yaxis_title="Convênio",
    )
    # Melhor leitura: maior no topo
    fig.update_yaxes(autorange="reversed")
    return fig


def _barh_chart_currency(
    df: pd.DataFrame,
    y_col: str,
    x_col: str,
    title: str,
    hover_lines: list[str],
    marker_color: str,
) -> go.Figure:
    """Gráfico de barras horizontais (R$), com hover rico."""
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df[x_col],
            y=df[y_col],
            orientation="h",
            marker_color=marker_color,
            hovertemplate="<br>".join(hover_lines) + "<extra></extra>",
        )
    )
    fig.update_layout(
        title=title,
        height=max(420, 26 * len(df)),
        margin=dict(l=10, r=10, t=60, b=10),
        xaxis_title="R$",
        yaxis_title="Convênio",
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def render(data: Dict[str, Any], ano_ref: int = DEFAULT_ANO_REF, centro: str | None = None) -> None:
    st.markdown("###  Eficiência Financeira")

    primary = st.get_option("theme.primaryColor") or "#2d8bba"
    c2 = _lighten_hex(primary, 0.35)  # variação mais clara
    c3 = _lighten_hex(primary, 0.60)  # mais clara ainda

    if not data:
        st.info("Nenhum JSON carregado. Atualize os dados no sidebar.")
        return

    # -------------------------
    # Filtros no topo (full width)
    # -------------------------
    meses = _month_labels()

    # 1) Barra de período ocupando 100% da largura
    mi, mf = st.select_slider(
        "Período",
        options=meses,
        value=(meses[0], meses[-1]),
        key="ef_periodo",
    )

    mes_ini = meses.index(mi) + 1
    mes_fim = meses.index(mf) + 1

    # Base geral por convênio no período
    df_g = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)
    if df_g.empty:
        st.info("Sem dados no período selecionado.")
        return

    # 2) Convênios abaixo, ocupando 100% da largura
    convenios = sorted(df_g["Convenio"].unique().tolist())

    selecionados = st.multiselect(
        "Convênios",
        options=convenios,
        default=convenios,
        key="ef_convenios",
    )

    df = df_g[df_g["Convenio"].isin(selecionados)].copy()
    if df.empty:
        st.warning("Nenhum convênio selecionado.")
        return


    # -------------------------
    # Métricas principais (por convênio)
    # -------------------------
    df["Faturado"] = df["Total Faturamento"].astype(float)

    # Pago = Remessas + Recurso (padrão do projeto)
    df["Pago"] = (
        df["Total Pagamento de Remessas"].astype(float)
        + df["Total Pagamento de Recurso"].astype(float)
    )

    # Imposto (se builder tiver calculado)
    df["Imposto"] = df.get("Total Imposto", 0.0).astype(float) if "Total Imposto" in df.columns else 0.0

    # Glosa (fallback)
    glosado_map, has_glosa_col = _scan_totals_glosado(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)
    df["Glosado"] = df["Convenio"].map(glosado_map).fillna(0.0).astype(float)

    has_imposto_col = _scan_has_imposto_column(data)

    # Taxas
    df["Taxa Recebimento (%)"] = df.apply(lambda r: _safe_pct(r["Pago"], r["Faturado"]), axis=1)
    df["Gap (R$)"] = df["Faturado"] - df["Pago"]

    df["Taxa Glosa (%)"] = df.apply(lambda r: _safe_pct(r["Glosado"], r["Faturado"]), axis=1)
    df["% Imposto sobre Faturado"] = df.apply(lambda r: _safe_pct(r["Imposto"], r["Faturado"]), axis=1)

    # Formatação pt-BR (para tooltip e KPIs)
    df["Faturado (fmt)"] = df["Faturado"].apply(format_currency_br)
    df["Pago (fmt)"] = df["Pago"].apply(format_currency_br)
    df["Gap (fmt)"] = df["Gap (R$)"].apply(format_currency_br)

    df["Glosado (fmt)"] = df["Glosado"].apply(format_currency_br)
    df["Imposto (fmt)"] = df["Imposto"].apply(format_currency_br)

    df["Taxa Recebimento (fmt)"] = df["Taxa Recebimento (%)"].apply(format_percent_br)
    df["Taxa Glosa (fmt)"] = df["Taxa Glosa (%)"].apply(format_percent_br)
    df["% Imposto (fmt)"] = df["% Imposto sobre Faturado"].apply(format_percent_br)

    # -------------------------
    # KPIs executivos
    # -------------------------
    st.markdown("#### KPIs do período")

    tot_fat = float(df["Faturado"].sum())
    tot_pag = float(df["Pago"].sum())
    pct_rec_geral = _safe_pct(tot_pag, tot_fat)

    tot_glo = float(df["Glosado"].sum())
    pct_glo_geral = _safe_pct(tot_glo, tot_fat)

    tot_imp = float(df["Imposto"].sum())
    pct_imp_geral = _safe_pct(tot_imp, tot_fat)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Faturado total", format_currency_br(tot_fat))
    k2.metric("Pago total", format_currency_br(tot_pag))
    k3.metric("% recebimento geral", format_percent_br(pct_rec_geral))

    if has_glosa_col:
        k4.metric(
            "Glosado total",
            format_currency_br(tot_glo),
            help=f"% glosa geral: {format_percent_br(pct_glo_geral)}",
        )
    else:
        k4.metric("Glosado total", "Glosa não disponível")

    if has_imposto_col:
        k5.metric(
            "Imposto total",
            format_currency_br(tot_imp),
            help=f"% imposto geral: {format_percent_br(pct_imp_geral)}",
        )
    else:
        k5.metric("Imposto total", "Imposto não disponível")

    # Mensagens de disponibilidade (não quebram a aba)
    if not has_glosa_col:
        st.info("Glosa não disponível: nenhuma coluna equivalente de glosa foi encontrada nas abas do período.")
    if not has_imposto_col:
        st.info("Imposto não disponível: nenhuma coluna de imposto foi encontrada nas abas do período.")

    # -------------------------
    # Gráfico 1 — Taxa de Recebimento por Convênio (%)
    # -------------------------
    st.markdown("#### Taxa de Recebimento por Convênio (%)")

    df_rec = df.sort_values("Taxa Recebimento (%)", ascending=False).copy()

    fig_rec = _barh_chart_percent(
        df=df_rec,
        y_col="Convenio",
        x_col="Taxa Recebimento (%)",
        title="Taxa de Recebimento por Convênio",
        hover_lines=[
            "<b>%{y}</b>",
            "Faturado: %{customdata[0]}",
            "Pago: %{customdata[1]}",
            "Taxa recebimento: %{customdata[2]}",
            "Gap (Faturado - Pago): %{customdata[3]}",
        ],
         marker_color=primary,
    )
    fig_rec.data[0].customdata = df_rec[["Faturado (fmt)", "Pago (fmt)", "Taxa Recebimento (fmt)", "Gap (fmt)"]].values
    apply_plotly_standard_layout(fig_rec, title="Taxa de Recebimento por Convênio", height=420)
    st.plotly_chart(fig_rec, use_container_width=True)

    # -------------------------
    # Gráfico 2 — Taxa de Glosa por Convênio (%)
    # -------------------------
    st.markdown("#### Taxa de Glosa por Convênio (%)")

    df_glo_plot = df.sort_values("Taxa Glosa (%)", ascending=False).copy()

    fig_glo = _barh_chart_percent(
        df=df_glo_plot,
        y_col="Convenio",
        x_col="Taxa Glosa (%)",
        title="Taxa de Glosa por Convênio",
        hover_lines=[
            "<b>%{y}</b>",
            "Faturado: %{customdata[0]}",
            "Glosado: %{customdata[1]}",
            "Taxa glosa: %{customdata[2]}",
        ],
        marker_color=c2,
    )
    fig_glo.data[0].customdata = df_glo_plot[["Faturado (fmt)", "Glosado (fmt)", "Taxa Glosa (fmt)"]].values
    apply_plotly_standard_layout(fig_glo, title="Taxa de Glosa por Convênio", height=420)
    st.plotly_chart(fig_glo, use_container_width=True)

    # -------------------------
    # Gráfico 3 — Impacto do Imposto por Convênio (R$)
    # -------------------------
    st.markdown("#### Impacto do Imposto por Convênio ($)")

    df_imp = df.sort_values("Imposto", ascending=False).copy()

    fig_imp = _barh_chart_currency(
        df=df_imp,
        y_col="Convenio",
        x_col="Imposto",
        title="Impacto do Imposto por Convênio",
        hover_lines=[
            "<b>%{y}</b>",
            "Faturado: %{customdata[0]}",
            "Imposto: %{customdata[1]}",
            "% imposto sobre faturado: %{customdata[2]}",
        ],
        marker_color=c3,
    )
    fig_imp.data[0].customdata = df_imp[["Faturado (fmt)", "Imposto (fmt)", "% Imposto (fmt)"]].values
    apply_plotly_standard_layout(fig_imp, title="Impacto do Imposto", height=420)
    st.plotly_chart(fig_imp, use_container_width=True)

    # -------------------------
    # Tabela de apoio (base de cálculo)
    # -------------------------
    with st.expander("Tabela de apoio — Métricas por convênio", expanded=False):
        cols = [
            "Convenio",
            "Faturado", "Pago", "Gap (R$)", "Taxa Recebimento (%)",
            "Glosado", "Taxa Glosa (%)",
            "Imposto", "% Imposto sobre Faturado",
        ]
        cols = [c for c in cols if c in df.columns]

        df_view = df[cols].copy()

        # Renomes para exibição
        df_view = df_view.rename(
            columns={
                "Convenio": "Convênio",
                "Faturado": "Faturado (R$)",
                "Pago": "Pago (R$)",
                "Gap (R$)": "Gap (R$)",
                "Taxa Recebimento (%)": "Taxa Recebimento (%)",
                "Glosado": "Glosado (R$)",
                "Taxa Glosa (%)": "Taxa Glosa (%)",
                "Imposto": "Imposto (R$)",
                "% Imposto sobre Faturado": "% Imposto/Faturado",
            }
        )

        # Formata números
        for c in ["Faturado (R$)", "Pago (R$)", "Gap (R$)", "Glosado (R$)", "Imposto (R$)"]:
            if c in df_view.columns:
                df_view[c] = df_view[c].apply(lambda v: format_currency_br(float(v)))

        for c in ["Taxa Recebimento (%)", "Taxa Glosa (%)", "% Imposto/Faturado"]:
            if c in df_view.columns:
                df_view[c] = df_view[c].apply(lambda v: format_percent_br(float(v)))

        # Ordena por faturado (se existir)
        if "Faturado (R$)" in df_view.columns:
            # (aqui está formatado em string, então ordenamos pela coluna original antes)
            pass

        st.dataframe(df_view, use_container_width=True, hide_index=True)