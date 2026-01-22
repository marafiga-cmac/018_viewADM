"""Helpers utilitários.

Este arquivo concentra:
- normalização de strings e headers
- conversões (número, data)
- formatação BR (R$ e %)
- criação de variações aceitas para 'Ref.' / 'Competência'
"""

from __future__ import annotations

import unicodedata
from datetime import datetime, date
from typing import Optional, List, Iterable, Set, Tuple


def _norm(s: str) -> str:
    """Normaliza string (minúsculo + sem acento)."""
    s = (s or "").strip().lower()
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def find_col_name(headers: List[str], candidates: List[str]) -> Optional[str]:
    """Procura um header na lista de candidatos, tolerante a acentos/caixa.

    Ex:
        headers = ['Ref.', 'Valor na Remessa']
        find_col_name(headers, ['Ref', 'Referência']) -> 'Ref.'
    """
    hmap = {_norm(h): h for h in headers}
    for c in candidates:
        if _norm(c) in hmap:
            return hmap[_norm(c)]
    return None


def to_number(v) -> float:
    """Converte string em número aceitando formatos BR/US. Vazio → 0.0."""
    if v is None:
        return 0.0
    s = str(v).replace("R$", "").replace(" ", "").strip()
    if not s:
        return 0.0
    try:
        return float(s.replace(".", "").replace(",", "."))
    except Exception:
        return 0.0


def to_date(v) -> Optional[date]:
    """Converte datas comuns da planilha.

    Aceita:
        17/12/2025, 2025-12-17, 17-12-2025, 17/12/25...
    """
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None

    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def format_currency_br(v: float) -> str:
    """Formata número como moeda BR: R$ 1.234,56"""
    s = f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def format_percent_br(v: float) -> str:
    """Formata percentual BR: 12,34%"""
    s = f"{v:,.2f}"
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s}%"


# --- Referências mensais (Ref.) ---
PT_ABBR = ["jan.", "fev.", "mar.", "abr.", "mai.", "jun.", "jul.", "ago.", "set.", "out.", "nov.", "dez."]


def month_iter(y1: int, m1: int, y2: int, m2: int) -> Iterable[Tuple[int, int]]:
    """Itera por meses, inclusivo."""
    y, m = y1, m1
    while (y < y2) or (y == y2 and m <= m2):
        yield y, m
        m += 1
        if m == 13:
            m = 1
            y += 1


def norm_ref(s: str) -> str:
    """Normalização leve para comparar refs (remove espaços e baixa caixa)."""
    s = (s or "").strip().lower()
    return s.replace(" ", "")


def make_accepted_refs(y1: int, m1: int, y2: int, m2: int) -> Set[str]:
    """Gera variações aceitáveis de Ref. para o intervalo (mês/ano).

    A planilha costuma ter 'Ref.' em vários formatos (ex: 'jan./2025', '01/25', 'jan-25', '012025').
    Esta função cria um conjunto de possibilidades e normaliza para comparar de forma robusta.
    """
    accepted = set()
    for y, m in month_iter(y1, m1, y2, m2):
        ab = PT_ABBR[m - 1]            # "jan."
        ab_nd = ab.replace(".", "")    # "jan"
        yy = y % 100                   # 2 dígitos do ano

        # barra (ano 4)
        accepted.update({f"{ab}/{y}", f"{ab_nd}/{y}", f"{m:02d}/{y}", f"{m}/{y}"})
        # hífen (ano 4)
        accepted.update({f"{ab}-{y}", f"{ab_nd}-{y}", f"{m:02d}-{y}", f"{m}-{y}"})
        # barra (ano 2)
        accepted.update({f"{ab}/{yy}", f"{ab_nd}/{yy}", f"{m:02d}/{yy}", f"{m}/{yy}"})
        # hífen (ano 2)
        accepted.update({f"{ab}-{yy}", f"{ab_nd}-{yy}", f"{m:02d}-{yy}", f"{m}-{yy}"})
        # sem separador
        accepted.update({
            f"{ab}{y}", f"{ab_nd}{y}", f"{ab}{yy}", f"{ab_nd}{yy}",
            f"{m:02d}{y}", f"{m}{y}", f"{m:02d}{yy}", f"{m}{yy}",
        })

    return {norm_ref(x) for x in accepted}
