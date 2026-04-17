"""Aba: 📅 Visão mensal.

- topo: seletor de período (geral do período)
- depois: visão mês a mês (como no seu script original)
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict

import pandas as pd
import streamlit as st

from ...config import DEFAULT_ANO_REF, EXCLUDED_TABS
from ...builders import build_df_geral
from ...utils import (
    find_col_name,
    make_accepted_refs,
    norm_ref,
    to_number,
    to_date,
    format_currency_br,
)


MESES_NOMES = [
    "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
    "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
]


def _render_totais_kpis(
    *,
    tot_fat: float,
    tot_pag_rem: float,
    tot_pag_rec: float,
    tot_glosa: float,
    tot_gmant: float,
    tot_imp: float,
    tot_inad_fat: float,
    tot_inad_rec: float,
    ) -> None:

    def _kpi_card_center(titulo: str, valor: str) -> None:
        st.markdown(
            f"""
            <div style="width:100%; text-align:center; padding:0.25rem 0;">
                <div style="font-size:0.9rem; opacity:0.75; margin-bottom:0.15rem;">
                    {titulo}
                </div>
                <div style="font-size:1.6rem; font-weight:700; line-height:1.1;">
                    {valor}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    r1c1, r1c2, r1c3 = st.columns(3)
    with r1c1:
        _kpi_card_center("Total Faturamento", format_currency_br(tot_fat))
    with r1c2:
        _kpi_card_center("Total Pagamento de Remessas", format_currency_br(tot_pag_rem))
    with r1c3:
        _kpi_card_center("Total Pagamento de Recurso", format_currency_br(tot_pag_rec))

    r2c1, r2c2, r2c3, r2c4, r2c5 = st.columns(5)
    with r2c1:
        _kpi_card_center("Total Glosa", format_currency_br(tot_glosa))
    with r2c2:
        _kpi_card_center("Total Glosa Mantida", format_currency_br(tot_gmant))
    with r2c3:
        _kpi_card_center("Total Imposto", format_currency_br(tot_imp))
    with r2c4:
        _kpi_card_center("Total Inadimplência do Faturamento", format_currency_br(tot_inad_fat))
    with r2c5:
        _kpi_card_center("Total Inadimplência Recurso de Glosa", format_currency_br(tot_inad_rec))

        st.markdown("</div>", unsafe_allow_html=True)

def render(data: Dict[str, Any], ano_ref: int = DEFAULT_ANO_REF) -> None:
    st.markdown("### Filtrar por período")

    sheets = (data.get("sheets") or {})

    # Barra (slider) mês até mês
    meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

    mi, mf = st.select_slider(
        "Período",
        options=meses,
        value=(meses[0], meses[-1]),
        key="vm_periodo",
    )

    mes_ini_topo = meses.index(mi) + 1
    mes_fim_topo = meses.index(mf) + 1

    st.caption(f"Período selecionado: **{mi} → {mf}** ({ano_ref})")


    # Geral do período (por convênio)
    df_geral_periodo = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini_topo, mes_fim=mes_fim_topo)

    if df_geral_periodo.empty:
        st.info("Sem dados no período selecionado.")
    else:
        tot_fat = float(df_geral_periodo["Total Faturamento"].sum())
        tot_pag_rem = float(df_geral_periodo["Total Pagamento de Remessas"].sum())
        tot_pag_rec = float(df_geral_periodo["Total Pagamento de Recurso"].sum())
        tot_gmant = float(df_geral_periodo["Total Glosa Mantida"].sum())
        tot_imp = float(df_geral_periodo["Total Imposto"].sum())
        tot_inad_fat = float(df_geral_periodo["Total Inadimplência do Faturamento"].sum())
        tot_inad_rec = float(df_geral_periodo["Total Inadimplência Recurso de Glosa"].sum())
        tot_glosa = float(df_geral_periodo["Total Glosa"].sum())

        _render_totais_kpis(
            tot_fat=tot_fat,
            tot_pag_rem=tot_pag_rem,
            tot_pag_rec=tot_pag_rec,
            tot_glosa=tot_glosa,
            tot_gmant=tot_gmant,
            tot_imp=tot_imp,
            tot_inad_fat=tot_inad_fat,
            tot_inad_rec=tot_inad_rec,
        )

        

        with st.expander("Ver tabela do geral do período"):
            df_tbl = df_geral_periodo.copy()
            for c in df_tbl.columns:
                if c != "Convenio":
                    df_tbl[c] = df_tbl[c].apply(format_currency_br)
            st.dataframe(df_tbl, use_container_width=True)

    st.markdown("---")
    st.markdown("### Visão geral")

    for mes in range(1, 13):
        accepted_refs_mes = make_accepted_refs(ano_ref, mes, ano_ref, mes)
        resumo_mes = []

        for aba, content in sheets.items():
            if aba in EXCLUDED_TABS:
                continue

            headers = content.get("headers") or []
            rows = content.get("rows") or []
            if not headers or not rows:
                continue

            cref = find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
            crem = find_col_name(headers, ["Valor na Remessa", "Valor envio XML"])
            cpg = find_col_name(headers, ["Valor pgto", "Valor Pgto", "Valor pagamento"])
            cpago = find_col_name(headers, ["Valor pago"])
            cglo = find_col_name(headers, ["Valor glosado", "Glosa", "Valor glosa"])
            crec = find_col_name(headers, ["Valor recursado", "Valor Recursado", "Valor recurso"])
            cgmant = find_col_name(headers, ["Glosa mantida", "Glosa Mantida"])
            cimp = find_col_name(headers, ["Imposto", "Impostos"])
            cprev = find_col_name(headers, ["Data Prevista Pgto.", "Data Prevista Pgto", "Data Prevista Pgto"])
            cprev_rec = find_col_name(
                headers,
                ["Data prevista de pgto recurso", "Data Prevista de Pgto Recurso", "Data prevista pgto recurso"],
            )

            tr = tp = tg = 0.0
            tpago = trec = tgmant = 0.0
            timp = 0.0

            t_inad_fat = 0.0
            t_inad_rec_glosa = 0.0

            for r in rows:
                if cref and norm_ref(r.get(cref)) not in accepted_refs_mes:
                    continue

                tr += to_number(r.get(crem)) if crem else 0.0
                tp += to_number(r.get(cpg)) if cpg else 0.0
                tpago += to_number(r.get(cpago)) if cpago else 0.0
                tg += to_number(r.get(cglo)) if cglo else 0.0
                trec += to_number(r.get(crec)) if crec else 0.0
                tgmant += to_number(r.get(cgmant)) if cgmant else 0.0
                timp += to_number(r.get(cimp)) if cimp else 0.0

                # inadimplência faturada (vencido)
                is_vencido_fat = False
                if cprev and str(r.get(cprev)).strip():
                    dt_prev = to_date(r.get(cprev))
                    if dt_prev and date.today() > dt_prev:
                        is_vencido_fat = True
                elif ano_ref < date.today().year:
                    is_vencido_fat = True

                if is_vencido_fat:
                    v_rem = to_number(r.get(crem)) if crem else 0.0
                    v_pgto = to_number(r.get(cpg)) if cpg else 0.0
                    v_glos = to_number(r.get(cglo)) if cglo else 0.0
                    v_imp = to_number(r.get(cimp)) if cimp else 0.0
                    t_inad_fat += (v_rem - v_pgto - v_glos - v_imp)

                # inadimplência recurso de glosa (vencido)
                is_vencido_rec = False
                if cprev_rec and str(r.get(cprev_rec)).strip():
                    dt_prev_rec = to_date(r.get(cprev_rec))
                    if dt_prev_rec and date.today() > dt_prev_rec:
                        is_vencido_rec = True
                elif ano_ref < date.today().year:
                    is_vencido_rec = True

                if is_vencido_rec:
                    v_glos = to_number(r.get(cglo)) if cglo else 0.0
                    v_pago = to_number(r.get(cpago)) if cpago else 0.0
                    v_gmant = to_number(r.get(cgmant)) if cgmant else 0.0
                    t_inad_rec_glosa += (v_glos - v_pago - v_gmant)

            if tr == 0 and tp == 0 and tpago == 0 and tg == 0 and trec == 0 and tgmant == 0 and timp == 0:
                continue

            resumo_mes.append(
                {
                    "Convenio": aba,
                    "Valor total Remessas": tr,
                    "Valor total Pagamento": tp,
                    "Valor total Pago Recurso": tpago,
                    "Valor Total Recursado": trec,
                    "Valor Total Glosa Mantida": tgmant,
                    "Valor Total Imposto": timp,
                    "Valor Total Glosa": tg,
                    "Inadimplência do Faturamento": t_inad_fat,
                    "Inadimplência Recurso de Glosa": t_inad_rec_glosa,
                }
            )

        st.markdown(f"#### {MESES_NOMES[mes-1]} / {ano_ref}")
        if not resumo_mes:
            st.info("Sem dados para este mês.")
            st.markdown("---")
            continue

        df_mes = pd.DataFrame(resumo_mes)

        tot_rem = float(df_mes["Valor total Remessas"].sum())
        tot_pag_base = float(df_mes["Valor total Pagamento"].sum())
        tot_pag_rec = float(df_mes["Valor total Pago Recurso"].sum())
        tot_gmant = float(df_mes["Valor Total Glosa Mantida"].sum())
        tot_imp = float(df_mes["Valor Total Imposto"].sum())
        tot_inad_fat = float(df_mes["Inadimplência do Faturamento"].sum())
        tot_inad_rec_glosa = float(df_mes["Inadimplência Recurso de Glosa"].sum())
        tot_glosa = float(df_mes["Valor Total Glosa"].sum())

        _render_totais_kpis(
            tot_fat=tot_rem,
            tot_pag_rem=tot_pag_base,
            tot_pag_rec=tot_pag_rec,
            tot_glosa=tot_glosa,
            tot_gmant=tot_gmant,
            tot_imp=tot_imp,
            tot_inad_fat=tot_inad_fat,
            tot_inad_rec=tot_inad_rec_glosa,
        )

        # tabela formatada
        df_mes_fmt = df_mes.copy()
        ordered_cols = [
            "Convenio",
            "Valor total Remessas",
            "Valor total Pagamento",
            "Valor Total Glosa",
            "Valor Total Recursado",
            "Valor total Pago Recurso",
            "Valor Total Glosa Mantida",
            "Valor Total Imposto",
            "Inadimplência do Faturamento",
            "Inadimplência Recurso de Glosa",
        ]
        ordered_cols = [c for c in ordered_cols if c in df_mes_fmt.columns]
        df_mes_fmt = df_mes_fmt[ordered_cols]

        for c in ordered_cols:
            if c != "Convenio":
                df_mes_fmt[c] = df_mes_fmt[c].apply(format_currency_br)

        st.dataframe(df_mes_fmt, use_container_width=True)
        st.markdown("---")
