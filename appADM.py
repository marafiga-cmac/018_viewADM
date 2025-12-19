from __future__ import annotations

import json
import unicodedata
from datetime import datetime, date
from pathlib import Path
from typing import Optional, List

import gspread
import pandas as pd
import streamlit as st
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

# =============================
# CONFIGURAÇÕES GERAIS
# =============================

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

APP_DIR = Path(".").resolve()

# Pasta para cache do OAuth (client_secret + token)
CACHE_DIR = APP_DIR / ".oauth_cache"
CACHE_DIR.mkdir(exist_ok=True)

CLIENT_SECRET_PATH = CACHE_DIR / "client_secret.json"
TOKEN_PATH = CACHE_DIR / "token.json"

# Pasta onde ficará SEMPRE o JSON em vigor
JSON_DIR = APP_DIR / "json_data"
JSON_DIR.mkdir(exist_ok=True)

# Centros médicos (mesmos IDs do projeto base)
CENTER_MAP = {
    "CMAC": "1d6JCsv9LDYORig-951yzHo1qiwqnvpQD2TI3v8as7_8",
    "CMAP": "1GSDhVvYCyiQ4DYu9a00eTuzSCWvP3FY7nF4nRT2ual4",
}

# Abas da planilha que serão ignoradas
EXCLUDED_TABS = {
    "Emissão NF",
    "Dashboard",
    "Resumo",
    "Orientações Gerais",
    "Visão geral de pagamentos 2025",
    "Visão geral de R. Glosas 2025",
    "Dashboard - Recurso de glosa",
    "Global Curitiba",
    "Eletrosul",
    "Percentual de glosas",
    "Santa Casa",
    "Cabergs",
}

st.set_page_config(page_title="Base Sheets → JSON", layout="wide")

# =============================
# HELPERS – NORMALIZAÇÃO / NÚMEROS / REF
# =============================


def _norm(s: str) -> str:
    s = (s or "").strip().lower()
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _find_col_name(headers: List[str], candidates: List[str]) -> Optional[str]:
    """Procura um header na lista de candidatos, tolerante a acentos/caixa."""
    hmap = {_norm(h): h for h in headers}
    for c in candidates:
        if _norm(c) in hmap:
            return hmap[_norm(c)]
    return None


def _to_number(v) -> float:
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

def _to_date(v) -> Optional[date]:
    """Converte datas comuns da planilha (ex: 17/12/2025, 2025-12-17, 17-12-2025)."""
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None

    # tenta formatos comuns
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
PT_ABBR = [
    "jan.",
    "fev.",
    "mar.",
    "abr.",
    "mai.",
    "jun.",
    "jul.",
    "ago.",
    "set.",
    "out.",
    "nov.",
    "dez.",
]


def _month_iter(y1: int, m1: int, y2: int, m2: int):
    y, m = y1, m1
    while (y < y2) or (y == y2 and m <= m2):
        yield y, m
        m += 1
        if m == 13:
            m = 1
            y += 1


def norm_ref(s: str) -> str:
    s = (s or "").strip().lower()
    return s.replace(" ", "")


def make_accepted_refs(y1: int, m1: int, y2: int, m2: int) -> set:
    """Gera variações aceitáveis de Ref. para o intervalo (mês/ano)."""
    accepted = set()
    for y, m in _month_iter(y1, m1, y2, m2):
        ab = PT_ABBR[m - 1]  # "jan." etc.
        ab_nd = ab.replace(".", "")  # "jan"
        yy = y % 100  # 2 dígitos do ano

        # Formatos com barra (ano 4 dígitos)
        accepted.update(
            {
                f"{ab}/{y}",
                f"{ab_nd}/{y}",
                f"{m:02d}/{y}",
                f"{m}/{y}",
            }
        )
        # Formatos com hífen (ano 4 dígitos)
        accepted.update(
            {
                f"{ab}-{y}",
                f"{ab_nd}-{y}",
                f"{m:02d}-{y}",
                f"{m}-{y}",
            }
        )
        # Formatos com barra (ano 2 dígitos)
        accepted.update(
            {
                f"{ab}/{yy}",
                f"{ab_nd}/{yy}",
                f"{m:02d}/{yy}",
                f"{m}/{yy}",
            }
        )
        # Formatos com hífen (ano 2 dígitos)
        accepted.update(
            {
                f"{ab}-{yy}",
                f"{ab_nd}-{yy}",
                f"{m:02d}-{yy}",
                f"{m}-{yy}",
            }
        )
        # Sem separador, com 4 e 2 dígitos
        accepted.update(
            {
                f"{ab}{y}",
                f"{ab_nd}{y}",
                f"{ab}{yy}",
                f"{ab_nd}{yy}",
                f"{m:02d}{y}",
                f"{m}{y}",
                f"{m:02d}{yy}",
                f"{m}{yy}",
            }
        )
    # Normaliza tudo
    return {norm_ref(x) for x in accepted}


# =============================
# AUTENTICAÇÃO GOOGLE
# =============================


def save_uploaded_client_secret(uploaded) -> Path:
    """Salva o client_secret.json enviado via upload na pasta .oauth_cache."""
    data = uploaded.read()
    CLIENT_SECRET_PATH.write_bytes(data)
    return CLIENT_SECRET_PATH


def ensure_credentials() -> Credentials:
    """Garante credenciais válidas, reutilizando token salvo em disco."""
    creds: Optional[Credentials] = None

    # Tenta carregar token existente
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
        except Exception:
            creds = None

    # Se expirado, tenta refresh
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            creds = None

    # Se ainda não houver credenciais válidas, abre fluxo de OAuth
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRET_PATH), SCOPES
        )
        creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return creds


# =============================
# JSON – PASTA ÚNICA E ARQUIVO ÚNICO
# =============================


def limpar_json_anteriores() -> None:
    """Remove todos os arquivos .json existentes na pasta JSON_DIR."""
    if JSON_DIR.exists():
        for old in JSON_DIR.glob("*.json"):
            try:
                old.unlink()
            except FileNotFoundError:
                pass


def get_existing_json_file() -> Optional[Path]:
    """
    Retorna o arquivo JSON existente na pasta JSON_DIR, se houver.
    Se houver mais de um (não deveria), pega o mais recente.
    """
    if not JSON_DIR.exists():
        return None

    files = [p for p in JSON_DIR.glob("*.json") if p.is_file()]
    if not files:
        return None

    # Pega o mais recente pelo mtime
    latest = max(files, key=lambda p: p.stat().st_mtime)
    return latest


# =============================
# EXPORTAÇÃO SHEETS → JSON
# =============================


def export_sheets_structured(
    gc: gspread.Client, spreadsheet_id: str, centro: str
) -> Path:
    """
    Lê todas as abas (exceto EXCLUDED_TABS), cabeçalho na linha 10
    e salva JSON estruturado em arquivo ÚNICO dentro da pasta JSON_DIR.

    Estrutura:
    {
      "centro": "CMAC" ou "CMAP",
      "spreadsheetId": ...,
      "generated_at": "...",
      "sheets": {
         "NomeAba": {
             "headers": [...],
             "rows": [ {header: valor, ...}, ... ]
         }
      }
    }
    """
    sh = gc.open_by_key(spreadsheet_id)

    result = {
        "centro": centro,
        "spreadsheetId": spreadsheet_id,
        "generated_at": datetime.now().isoformat(),
        "sheets": {},
    }

    header_idx = 9  # linha 10 (0-based)

    for ws in sh.worksheets():
        if ws.title in EXCLUDED_TABS:
            continue

        vals = ws.get_all_values()
        if len(vals) <= header_idx:
            continue

        headers = [h.strip() for h in vals[header_idx]]
        data_rows = vals[header_idx + 1 :]
        rows = []

        for r in data_rows:
            rec = {h: (r[i] if i < len(r) else "") for i, h in enumerate(headers)}
            # ignora linhas totalmente vazias
            if any(str(v).strip() for v in rec.values()):
                rows.append(rec)

        result["sheets"][ws.title] = {"headers": headers, "rows": rows}

    # Garante que sempre exista SOMENTE um JSON na pasta
    limpar_json_anteriores()

    fname = f"dados_{centro.lower()}.json"
    path = JSON_DIR / fname
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return path


# =============================
# UI – SIDEBAR (AUTENTICAÇÃO / ATUALIZAÇÃO)
# =============================

st.sidebar.header("🔐 Autenticação Google / Atualização")

# Seleção do centro médico (usa CENTER_MAP)
centro = st.sidebar.selectbox("Centro médico", list(CENTER_MAP.keys()))

# Upload do client_secret.json
uploaded = st.sidebar.file_uploader("Envie o client_secret.json", type="json")
if uploaded:
    save_uploaded_client_secret(uploaded)
    st.sidebar.success("client_secret.json salvo na pasta .oauth_cache!")

# Botão para atualizar (chama API Google Sheets e gera o JSON)
if st.sidebar.button("🔄 Atualizar dados"):
    if not CLIENT_SECRET_PATH.exists():
        st.sidebar.error("Envie o client_secret.json primeiro.")
    else:
        try:
            creds = ensure_credentials()
            gc = gspread.authorize(creds)

            path = export_sheets_structured(gc, CENTER_MAP[centro], centro)
            st.session_state["json_export_path"] = str(path)

            # já carrega o conteúdo em memória também
            try:
                st.session_state["json_data"] = json.loads(
                    path.read_text(encoding="utf-8")
                )
            except Exception:
                st.session_state.pop("json_data", None)

            st.sidebar.success(f"JSON gerado e salvo: {path.name}")
        except Exception as e:
            st.sidebar.error(f"Erro ao atualizar dados: {e}")


# =============================
# MAIN – CARREGAR JSON EXISTENTE
# =============================

st.title("Base – Google Sheets → JSON")

# Se ainda não temos caminho em sessão, tenta achar JSON na pasta ao abrir o app
if "json_export_path" not in st.session_state:
    existing = get_existing_json_file()
    if existing is not None:
        st.session_state["json_export_path"] = str(existing)
        try:
            st.session_state["json_data"] = json.loads(
                existing.read_text(encoding="utf-8")
            )
        except Exception:
            st.session_state.pop("json_data", None)

jp = st.session_state.get("json_export_path")
data = st.session_state.get("json_data")

if jp and Path(jp).exists() and data is None:
    try:
        data = json.loads(Path(jp).read_text(encoding="utf-8"))
        st.session_state["json_data"] = data
    except Exception as e:
        st.error(f"Não foi possível ler o JSON em uso: {e}")
        data = None

if not jp or not Path(jp).exists() or data is None:
    st.warning(
        "Nenhum arquivo JSON válido foi encontrado na pasta de dados.\n\n"
        "Use a barra lateral para selecionar o **Centro médico**, "
        "enviar o **client_secret.json** e clicar em **'🔄 Atualizar dados'** "
        "para gerar o primeiro JSON."
    )
else:
    # =============================
    # VIEW 1 – VISÃO MENSAL (igual à aba original)
    # =============================
    vis_tabs = st.tabs(["📅 Visão mensal"])

    with vis_tabs[0]:
        st.markdown("### Visão mensal por convênio")

        # Ano de referência: SEM seletor → ano atual
        ano_ref = date.today().year

        # Meses em texto pra exibir títulos bonitos
        meses_nomes = [
            "Janeiro",
            "Fevereiro",
            "Março",
            "Abril",
            "Maio",
            "Junho",
            "Julho",
            "Agosto",
            "Setembro",
            "Outubro",
            "Novembro",
            "Dezembro",
        ]

        sheets = (data.get("sheets") or {})

        for mes in range(1, 13):
            accepted_refs_mes = make_accepted_refs(ano_ref, mes, ano_ref, mes)
            resumo_mes = []

            # Mesma lógica da aba "Visão mensal" original, varrendo o JSON
            for aba, content in sheets.items():
                if aba in EXCLUDED_TABS:
                    continue

                headers = content.get("headers") or []
                rows = content.get("rows") or []
                if not headers or not rows:
                    continue

                cref = _find_col_name(
                    headers, ["Ref.", "Ref", "Referência", "Competência"]
                )
                crem = _find_col_name(headers, ["Valor na Remessa"])
                cpg = _find_col_name(
                    headers, ["Valor pgto", "Valor Pgto", "Valor pagamento"]
                )
                cpago = _find_col_name(headers, ["Valor pago"])
                cglo = _find_col_name(
                    headers, ["Valor glosado", "Glosa", "Valor glosa"]
                )
                crec = _find_col_name(
                    headers, ["Valor recursado", "Valor Recursado"]
                )
                cgmant = _find_col_name(
                    headers, ["Glosa mantida", "Glosa Mantida"]
                )
                cimp = _find_col_name(headers, ["Imposto", "Impostos"]
                )
                cprev = _find_col_name(headers, ["Data Prevista Pgto.", "Data Prevista Pgto", "Data Prevista Pgto"]
                )
                cprev_rec = _find_col_name(
                    headers,
                    ["Data prevista de pgto recurso", "Data Prevista de Pgto Recurso", "Data prevista pgto recurso"]
                )
                cpago_ae = _find_col_name(
                    headers,
                    ["valor Pago", "valor pago", "Valor pago", "Valor Pago"]
                )

                # Totais por convênio naquele mês
                tr = tp = tg = 0.0  # Remessa, Pagamento, Glosa total
                tpago = trec = tgmant = 0.0  # Pago recurso, Recursado, Glosa mantida
                timp = 0.0  # Imposto

                t_inad_fat = 0.0
                t_inad_rec_glosa = 0.0

                for r in rows:
                    # Filtra apenas as refs daquele mês/ano
                    if cref and norm_ref(r.get(cref)) not in accepted_refs_mes:
                        continue

                    # Faturamento
                    tr += _to_number(r.get(crem)) if crem else 0.0
                    # Pagamento (somente coluna "Valor pgto")
                    tp += _to_number(r.get(cpg)) if cpg else 0.0
                    # Valor pago em recurso de glosa
                    tpago += _to_number(r.get(cpago)) if cpago else 0.0
                    # Glosa total
                    tg += _to_number(r.get(cglo)) if cglo else 0.0
                    # Valor recursado
                    trec += _to_number(r.get(crec)) if crec else 0.0
                    # Glosa mantida
                    tgmant += _to_number(r.get(cgmant)) if cgmant else 0.0
                    # Imposto
                    timp += _to_number(r.get(cimp)) if cimp else 0.0
                    # Inadimplência faturada
                    if cprev:
                        dt_prev = _to_date(r.get(cprev))
                        if dt_prev and date.today() > dt_prev:
                            v_rem = _to_number(r.get(crem)) if crem else 0.0
                            v_pgto = _to_number(r.get(cpg)) if cpg else 0.0
                            v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                            v_imp  = _to_number(r.get(cimp)) if cimp else 0.0
                            t_inad_fat += (v_rem - v_pgto - v_glos - v_imp)

                    # Inadimplência Recurso de Glosa (somente se estiver vencido)
                    if cprev_rec:
                        dt_prev_rec = _to_date(r.get(cprev_rec))
                        if dt_prev_rec and date.today() > dt_prev_rec:
                            v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                            v_pago = _to_number(r.get(cpago)) if cpago else 0.0
                            v_gmant = _to_number(r.get(cgmant)) if cgmant else 0.0

                            t_inad_rec_glosa += (v_glos - v_pago - v_gmant)
                            
                # Se não teve nenhum valor, pula convênio
                if (
                    tr == 0
                    and tp == 0
                    and tpago == 0
                    and tg == 0
                    and trec == 0
                    and tgmant == 0
                    and timp == 0
                ):
                    continue

                # Inadimplência por convênio (mesma lógica do código original)
                inad_faturamento = t_inad_fat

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
                        "Inadimplência do Faturamento": inad_faturamento,
                        "Inadimplência Recurso de Glosa": t_inad_rec_glosa,
                    }
                )

            # Se não houve dados naquele mês, só mostra aviso
            st.markdown(f"#### {meses_nomes[mes-1]} / {ano_ref}")
            if not resumo_mes:
                st.info("Sem dados para este mês.")
                st.markdown("---")
                continue

            df_mes = pd.DataFrame(resumo_mes)

            # Totais gerais daquele mês (mesma lógica da aba 1)
            tot_rem = float(df_mes["Valor total Remessas"].sum())
            tot_pag_base = float(df_mes["Valor total Pagamento"].sum())
            tot_pag_rec = float(df_mes["Valor total Pago Recurso"].sum())
            tot_glo = float(df_mes["Valor Total Glosa"].sum())
            tot_rec = float(df_mes["Valor Total Recursado"].sum())
            tot_gmant = float(df_mes["Valor Total Glosa Mantida"].sum())
            tot_imp = float(df_mes["Valor Total Imposto"].sum())
            tot_inad_fat = float(df_mes["Inadimplência do Faturamento"].sum())
            tot_inad_rec_glosa = float(df_mes["Inadimplência Recurso de Glosa"].sum())

            # Linha de métricas na ordem desejada
            c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
            c1.metric("Total Faturamento", format_currency_br(tot_rem))
            c2.metric("Total Pagamento de Remessas", format_currency_br(tot_pag_base))
            c3.metric("Total Pagamento de Recurso", format_currency_br(tot_pag_rec))
            c4.metric("Total Glosa Mantida", format_currency_br(tot_gmant))
            c5.metric("Total Imposto", format_currency_br(tot_imp))
            c6.metric("Total Inadimplência do Faturamento", format_currency_br(tot_inad_fat))
            c7.metric("Total Inadimplência Recurso de Glosa", format_currency_br(tot_inad_rec_glosa))


            # Formatação da tabela do mês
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
            ordered_cols = [
                c for c in ordered_cols if c in df_mes_fmt.columns
            ]
            df_mes_fmt = df_mes_fmt[ordered_cols]

            for c in [
                "Valor total Remessas",
                "Valor total Pagamento",
                "Valor total Pago Recurso",
                "Valor Total Recursado",
                "Valor Total Glosa Mantida",
                "Valor Total Imposto",
                "Valor Total Glosa",
                "Inadimplência do Faturamento",
                "Inadimplência Recurso de Glosa",
            ]:
                if c in df_mes_fmt.columns:
                    df_mes_fmt[c] = df_mes_fmt[c].apply(format_currency_br)

            st.dataframe(df_mes_fmt, use_container_width=True)
            st.markdown("---")
