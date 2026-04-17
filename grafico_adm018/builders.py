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
        "Total Glosa": "Valor glosado",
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
        crem = find_col_name(headers, ["Valor na Remessa", "Valor envio XML"])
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

        tr = tp = tpago = tg = tgmant = timp = 0.0
        t_inad_fat = 0.0
        t_inad_rec_glosa = 0.0

        for r in rows:
            if cref and norm_ref(r.get(cref)) not in accepted_refs_periodo:
                continue

            tr += to_number(r.get(crem)) if crem else 0.0
            tp += to_number(r.get(cpg)) if cpg else 0.0
            tpago += to_number(r.get(cpago)) if cpago else 0.0
            tg += to_number(r.get(cglo)) if cglo else 0.0
            tgmant += to_number(r.get(cgmant)) if cgmant else 0.0
            timp += to_number(r.get(cimp)) if cimp else 0.0
            # Inadimplência do Faturamento (vencido)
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

            # Inadimplência Recurso de Glosa (vencido)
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

        # se tudo zerado, não inclui
        if (
            tr == 0 and tp == 0 and tpago == 0 and tg == 0 and tgmant == 0 and timp == 0
            and t_inad_fat == 0 and t_inad_rec_glosa == 0
        ):
            continue

        resumo_geral.append(
            {
                "Convenio": aba,
                "Total Faturamento": tr,
                "Total Pagamento de Remessas": tp,
                "Total Pagamento de Recurso": tpago,
                "Total Glosa": tg,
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
            crem = find_col_name(headers, ["Valor na Remessa", "Valor envio XML"])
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

def build_df_evolucao_metricas(data: Dict[str, Any], ano_ref: int, mes_ini: int, mes_fim: int) -> pd.DataFrame:
    """Evolução mensal (LONGA) de múltiplas métricas por convênio.

    Retorna colunas:
      - Convenio
      - Competencia (YYYY-MM)
      - Mes (MM/YYYY)
      - Metrica (nome amigável)
      - Valor (float)
      - Valor (fmt) (R$)
    """
    if mes_ini > mes_fim:
        raise ValueError("mes_ini não pode ser maior que mes_fim")

    sheets = (data.get("sheets") or {})
    linhas: list[dict] = []

    # nomes padronizados (os mesmos do build_df_geral)
    METRICAS = [
        "Faturamento",
        "Pagamento de Remessas",
        "Pagamento de Recurso",
        "Glosa",
        "Glosa Mantida",
        "Imposto",
        "Inadimplência do Faturamento",
        "Inadimplência Recurso de Glosa",
    ]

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
            crem = find_col_name(headers, ["Valor na Remessa", "Valor envio XML"])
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

            # acumula por métrica
            v_fat = v_pg_rem = v_pg_rec = v_glosa = v_gmant = v_imp = 0.0
            v_inad_fat = 0.0
            v_inad_rec = 0.0

            for r in rows:
                if cref and norm_ref(r.get(cref)) not in accepted_refs_mes:
                    continue

                v_fat += to_number(r.get(crem)) if crem else 0.0
                v_pg_rem += to_number(r.get(cpg)) if cpg else 0.0
                v_pg_rec += to_number(r.get(cpago)) if cpago else 0.0
                v_glosa += to_number(r.get(cglo)) if cglo else 0.0
                v_gmant += to_number(r.get(cgmant)) if cgmant else 0.0
                v_imp += to_number(r.get(cimp)) if cimp else 0.0

                # Inadimplência do Faturamento (vencido)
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
                    v_imp_row = to_number(r.get(cimp)) if cimp else 0.0
                    v_inad_fat += (v_rem - v_pgto - v_glos - v_imp_row)

                # Inadimplência Recurso de Glosa (vencido)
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
                    v_gmant_row = to_number(r.get(cgmant)) if cgmant else 0.0
                    v_inad_rec += (v_glos - v_pago - v_gmant_row)

            comp = f"{ano_ref}-{mes:02d}"
            mes_lbl = f"{mes:02d}/{ano_ref}"

            valores = {
                "Faturamento": v_fat,
                "Pagamento de Remessas": v_pg_rem,
                "Pagamento de Recurso": v_pg_rec,
                "Glosa": v_glosa,
                "Glosa Mantida": v_gmant,
                "Imposto": v_imp,
                "Inadimplência do Faturamento": v_inad_fat,
                "Inadimplência Recurso de Glosa": v_inad_rec,
            }

            # inclui mesmo se 0 para manter linha contínua
            for nome in METRICAS:
                linhas.append(
                    {
                        "Convenio": aba,
                        "Competencia": comp,
                        "Mes": mes_lbl,
                        "Metrica": nome,
                        "Valor": float(valores.get(nome, 0.0)),
                    }
                )

    df = pd.DataFrame(linhas)
    if df.empty:
        return df

    df["Valor (fmt)"] = df["Valor"].apply(format_currency_br)
    df = df.sort_values(["Metrica", "Competencia", "Convenio"]).reset_index(drop=True)
    return df


def build_df_composicao(data: Dict[str, Any], ano_ref: int, mes_ini: int, mes_fim: int) -> pd.DataFrame:
    """Composição do faturamento/perdas no período (por convênio).

    Retorna um DataFrame com as colunas (sempre em float):
      - Convenio
      - Faturado
      - Pago
      - Glosado
      - Imposto
      - Inadimplencia
      - Perdas
      - Perdas_%  (0-100)

    Camada de fallback (documentada):
      1) Faturado: usa "Total Faturamento" (já agregado do JSON) se existir.
      2) Pago: usa a soma de "Total Pagamento de Remessas" + "Total Pagamento de Recurso".
         (Se alguma não existir, soma apenas a(s) disponível(eis)).
      3) Glosado: prioriza "Total Glosa Mantida" (é o que a planilha historicamente traz). 
         Se no futuro existir um total específico de "Valor glosado" agregado, você pode plugar aqui.
      4) Imposto: usa "Total Imposto".
      5) Inadimplência:
         - Se existir alguma coluna de inadimplência já calculada no projeto, soma as existentes.
         - Caso não exista, calcula como "Faturado - Pago" (regra solicitada).
         - Para manter coerência com as demais parcelas do donut, subtrai também Glosado e Imposto
           quando essas métricas existem (evita dupla contagem). Por fim, aplica clamp em 0.
    """

    # Reaproveita o agregador principal do projeto.
    df = build_df_geral(data, ano_ref, mes_ini, mes_fim)
    if df.empty:
        return df

    # --- helpers locais para pegar colunas com fallback ---
    def _col_or_zero(col: str) -> pd.Series:
        return df[col].astype(float) if col in df.columns else 0.0

    faturado = _col_or_zero("Total Faturamento")

    # Pago = Remessas + Recurso (se existir)
    pago = _col_or_zero("Total Pagamento de Remessas") + _col_or_zero("Total Pagamento de Recurso")

    # Glosado: usa "Glosa Mantida" como proxy (melhor disponível no projeto hoje)
    glosado = _col_or_zero("Total Glosa Mantida")

    imposto = _col_or_zero("Total Imposto")

    # Inadimplência: soma colunas existentes (quando o projeto já calcula), ou fallback.
    inad_cols = [
        "Total Inadimplência do Faturamento",
        "Total Inadimplência Recurso de Glosa",
    ]
    inad_existente = 0.0
    for c in inad_cols:
        inad_existente = inad_existente + _col_or_zero(c)

    # Regra solicitada: se não existir nada calculado, usar Faturado - Pago.
    inad = inad_existente
    if isinstance(inad_existente, float) or hasattr(inad_existente, "__float__"):
        # aqui é série? vamos tratar abaixo sem depender disso
        pass

    # Se as colunas de inad não existirem no DF, inad_existente vira float 0.0.
    # Detectamos isso via tipo/shape:
    if not any(c in df.columns for c in inad_cols):
        inad = (faturado - pago)

    # Para evitar dupla contagem quando glosado/imposto estão presentes, desconta.
    inad = (inad - glosado - imposto).clip(lower=0.0)

    out = pd.DataFrame(
        {
            "Convenio": df["Convenio"],
            "Faturado": faturado,
            "Pago": pago,
            "Glosado": glosado,
            "Imposto": imposto,
            "Inadimplencia": inad,
        }
    )

    out["Perdas"] = (out["Glosado"] + out["Imposto"] + out["Inadimplencia"]).astype(float)
    out["Perdas_%"] = out.apply(
        lambda r: (r["Perdas"] / r["Faturado"] * 100.0) if r["Faturado"] > 0 else 0.0,
        axis=1,
    )

    return out

