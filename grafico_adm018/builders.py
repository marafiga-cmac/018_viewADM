"""Builders de DataFrames a partir do JSON.

Aqui ficam as regras de cálculo e agregações:
- geral por convênio no período
- evolução mensal do faturamento
- resumo por convênio (tabelas)
"""

from __future__ import annotations

from datetime import date
from typing import Dict, Any

import pandas as pd

from .config import EXCLUDED_TABS
from .utils import (
    find_col_name,
    make_accepted_refs,
    norm_ref,
    to_number,
    to_date,
    format_currency_br,
)


def build_resumo_por_convenio(df: pd.DataFrame) -> dict:
    """Gera dicionário de tabelas (por convênio) para várias métricas."""
    colunas = {
        "Total Faturamento": "Valor na Remessa",
        "Total Pagamento de Remessas": "Valor pgto",
        "Total Pagamento de Recurso": "Valor pago",
        "Total Glosa Mantida": "Glosa mantida",
        "Total Imposto": "Imposto",
        "Total Inadimplência do Faturamento": "Inadimplência do Faturamento",
        "Total Inadimplência Recurso de Glosa": "Inadimplência Recurso de Glosa",
    }

    resumo = {}
    for titulo, coluna in colunas.items():
        if coluna in df.columns:
            resumo[titulo] = (
                df.groupby("Convenio")[coluna]
                .sum()
                .reset_index()
                .rename(columns={coluna: "Valor"})
            )
    return resumo


def build_df_geral(data: Dict[str, Any], ano_ref: int, mes_ini: int, mes_fim: int) -> pd.DataFrame:
    """Totais por convênio no período selecionado."""
    if mes_ini > mes_fim:
        raise ValueError("mes_ini não pode ser maior que mes_fim")

    accepted_refs_periodo = make_accepted_refs(ano_ref, mes_ini, ano_ref, mes_fim)
    sheets = (data.get("sheets") or {})

    resumo_geral = []

    for aba, content in sheets.items():
        if aba in EXCLUDED_TABS:
            continue

        headers = content.get("headers") or []
        rows = content.get("rows") or []
        if not headers or not rows:
            continue

        cref = find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
        crem = find_col_name(headers, ["Valor na Remessa"])
        cpg = find_col_name(headers, ["Valor pgto", "Valor Pgto", "Valor pagamento"])
        cpago = find_col_name(headers, ["Valor pago"])  # pago (recurso)
        cglo = find_col_name(headers, ["Valor glosado", "Glosa", "Valor glosa"])
        cgmant = find_col_name(headers, ["Glosa mantida", "Glosa Mantida"])
        cimp = find_col_name(headers, ["Imposto", "Impostos"])
        cprev = find_col_name(headers, ["Data Prevista Pgto.", "Data Prevista Pgto", "Data Prevista Pgto"])
        cprev_rec = find_col_name(
            headers,
            ["Data prevista de pgto recurso", "Data Prevista de Pgto Recurso", "Data prevista pgto recurso"],
        )

        tr = tp = tpago = tgmant = timp = 0.0
        t_inad_fat = 0.0
        t_inad_rec_glosa = 0.0

        for r in rows:
            if cref and norm_ref(r.get(cref)) not in accepted_refs_periodo:
                continue

            tr += to_number(r.get(crem)) if crem else 0.0
            tp += to_number(r.get(cpg)) if cpg else 0.0
            tpago += to_number(r.get(cpago)) if cpago else 0.0
            tgmant += to_number(r.get(cgmant)) if cgmant else 0.0
            timp += to_number(r.get(cimp)) if cimp else 0.0

            # Inadimplência do Faturamento (vencido)
            if cprev:
                dt_prev = to_date(r.get(cprev))
                if dt_prev and date.today() > dt_prev:
                    v_rem = to_number(r.get(crem)) if crem else 0.0
                    v_pgto = to_number(r.get(cpg)) if cpg else 0.0
                    v_glos = to_number(r.get(cglo)) if cglo else 0.0
                    v_imp = to_number(r.get(cimp)) if cimp else 0.0
                    t_inad_fat += (v_rem - v_pgto - v_glos - v_imp)

            # Inadimplência Recurso de Glosa (vencido)
            if cprev_rec:
                dt_prev_rec = to_date(r.get(cprev_rec))
                if dt_prev_rec and date.today() > dt_prev_rec:
                    v_glos = to_number(r.get(cglo)) if cglo else 0.0
                    v_pago = to_number(r.get(cpago)) if cpago else 0.0
                    v_gmant = to_number(r.get(cgmant)) if cgmant else 0.0
                    t_inad_rec_glosa += (v_glos - v_pago - v_gmant)

        # se tudo zerado, não inclui
        if (
            tr == 0 and tp == 0 and tpago == 0 and tgmant == 0 and timp == 0
            and t_inad_fat == 0 and t_inad_rec_glosa == 0
        ):
            continue

        resumo_geral.append(
            {
                "Convenio": aba,
                "Total Faturamento": tr,
                "Total Pagamento de Remessas": tp,
                "Total Pagamento de Recurso": tpago,
                "Total Glosa Mantida": tgmant,
                "Total Imposto": timp,
                "Total Inadimplência do Faturamento": t_inad_fat,
                "Total Inadimplência Recurso de Glosa": t_inad_rec_glosa,
            }
        )

    return pd.DataFrame(resumo_geral)


def build_df_evolucao_faturamento(data: Dict[str, Any], ano_ref: int, mes_ini: int, mes_fim: int) -> pd.DataFrame:
    """Evolução mensal do faturamento por convênio (formato LONGO)."""
    if mes_ini > mes_fim:
        raise ValueError("mes_ini não pode ser maior que mes_fim")

    sheets = (data.get("sheets") or {})
    linhas = []

    for mes in range(mes_ini, mes_fim + 1):
        accepted_refs_mes = make_accepted_refs(ano_ref, mes, ano_ref, mes)

        for aba, content in sheets.items():
            if aba in EXCLUDED_TABS:
                continue

            headers = content.get("headers") or []
            rows = content.get("rows") or []
            if not headers or not rows:
                continue

            cref = find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
            crem = find_col_name(headers, ["Valor na Remessa"])
            if not crem:
                continue

            total_mes = 0.0
            for r in rows:
                if cref and norm_ref(r.get(cref)) not in accepted_refs_mes:
                    continue
                total_mes += to_number(r.get(crem))

            # inclui zeros para linha contínua no gráfico
            linhas.append(
                {
                    "Convenio": aba,
                    "Competencia": f"{ano_ref}-{mes:02d}",
                    "Mes": f"{mes:02d}/{ano_ref}",
                    "Faturamento": float(total_mes),
                }
            )

    df = pd.DataFrame(linhas)
    if df.empty:
        return df

    df["Faturamento (fmt)"] = df["Faturamento"].apply(format_currency_br)
    df = df.sort_values(["Competencia", "Convenio"]).reset_index(drop=True)
    return df
