from __future__ import annotations

import base64
from textwrap import dedent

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

import altair as alt
# =============================
# CONFIGURAÇÕES GERAIS
# =============================

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]

APP_DIR = Path(".").resolve()

ASSETS_DIR = APP_DIR / "assets"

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

st.set_page_config(
    page_title="Gráfico Administrativo 018",
    page_icon=str(ASSETS_DIR / "icone_bot.ico"),
    layout="wide",
)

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

def build_resumo_por_convenio(df):
    colunas = {
        "Total Faturamento": "Valor na Remessa",
        "Total Pagamento de Remessas": "Valor pgto",
        "Total Pagamento de Recurso": "Valor pago",
        "Total Glosa Mantida": "Glosa mantida",
        "Total Imposto": "Imposto",
        "Total Inadimplência do Faturamento": "Inadimplência do Faturamento",
        "Total Inadimplência Recurso de Glosa": "Inadimplência Recurso de Glosa"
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

def build_df_geral(
    data: dict,
    ano_ref: int,
    mes_ini: int,
    mes_fim: int,
) -> pd.DataFrame:
    """Retorna um DataFrame com totais por convênio no período selecionado."""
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

        cref = _find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
        crem = _find_col_name(headers, ["Valor na Remessa"])
        cpg = _find_col_name(headers, ["Valor pgto", "Valor Pgto", "Valor pagamento"])
        cpago = _find_col_name(headers, ["Valor pago"])  # pago (recurso)
        cglo = _find_col_name(headers, ["Valor glosado", "Glosa", "Valor glosa"])
        cgmant = _find_col_name(headers, ["Glosa mantida", "Glosa Mantida"])
        cimp = _find_col_name(headers, ["Imposto", "Impostos"])
        cprev = _find_col_name(headers, ["Data Prevista Pgto.", "Data Prevista Pgto", "Data Prevista Pgto"])
        cprev_rec = _find_col_name(
            headers,
            ["Data prevista de pgto recurso", "Data Prevista de Pgto Recurso", "Data prevista pgto recurso"]
        )

        tr = tp = tpago = tgmant = timp = 0.0
        t_inad_fat = 0.0
        t_inad_rec_glosa = 0.0

        for r in rows:
            # filtra pelo período
            if cref and norm_ref(r.get(cref)) not in accepted_refs_periodo:
                continue

            tr += _to_number(r.get(crem)) if crem else 0.0
            tp += _to_number(r.get(cpg)) if cpg else 0.0
            tpago += _to_number(r.get(cpago)) if cpago else 0.0
            tgmant += _to_number(r.get(cgmant)) if cgmant else 0.0
            timp += _to_number(r.get(cimp)) if cimp else 0.0

            # Inadimplência do Faturamento (vencido)
            if cprev:
                dt_prev = _to_date(r.get(cprev))
                if dt_prev and date.today() > dt_prev:
                    v_rem = _to_number(r.get(crem)) if crem else 0.0
                    v_pgto = _to_number(r.get(cpg)) if cpg else 0.0
                    v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                    v_imp  = _to_number(r.get(cimp)) if cimp else 0.0
                    t_inad_fat += (v_rem - v_pgto - v_glos - v_imp)

            # Inadimplência Recurso de Glosa (vencido)
            if cprev_rec:
                dt_prev_rec = _to_date(r.get(cprev_rec))
                if dt_prev_rec and date.today() > dt_prev_rec:
                    v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                    v_pago = _to_number(r.get(cpago)) if cpago else 0.0
                    v_gmant = _to_number(r.get(cgmant)) if cgmant else 0.0
                    t_inad_rec_glosa += (v_glos - v_pago - v_gmant)

        # se tudo zerado, não inclui
        if (
            tr == 0 and tp == 0 and tpago == 0 and tgmant == 0 and timp == 0
            and t_inad_fat == 0 and t_inad_rec_glosa == 0
        ):
            continue

        resumo_geral.append({
            "Convenio": aba,
            "Total Faturamento": tr,
            "Total Pagamento de Remessas": tp,
            "Total Pagamento de Recurso": tpago,
            "Total Glosa Mantida": tgmant,
            "Total Imposto": timp,
            "Total Inadimplência do Faturamento": t_inad_fat,
            "Total Inadimplência Recurso de Glosa": t_inad_rec_glosa,
        })

    return pd.DataFrame(resumo_geral)

def build_df_evolucao_faturamento(
    data: dict,
    ano_ref: int,
    mes_ini: int,
    mes_fim: int,
) -> pd.DataFrame:
    """
    Retorna um DataFrame LONGO com evolução mensal do faturamento por convênio:
    colunas: [Convenio, Competencia (YYYY-MM), Mes (label), Faturamento]
    """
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

            cref = _find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
            crem = _find_col_name(headers, ["Valor na Remessa"])

            if not crem:
                continue

            total_mes = 0.0
            for r in rows:
                if cref and norm_ref(r.get(cref)) not in accepted_refs_mes:
                    continue
                total_mes += _to_number(r.get(crem))

            # inclui mesmo se zero? normalmente não; mas pra linha contínua é útil incluir zeros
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

    # coluna formatada pra tooltip
    df["Faturamento (fmt)"] = df["Faturamento"].apply(format_currency_br)

    # ordenação temporal
    df = df.sort_values(["Competencia", "Convenio"]).reset_index(drop=True)
    return df


# =============================
# UI – SIDEBAR (AUTENTICAÇÃO / ATUALIZAÇÃO)
# =============================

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
# HEADER DO APP (LOGO + TÍTULO + CENTRO)
# =============================

# =============================
# HEADER DO APP (LOGO + TÍTULO + CENTRO)
# =============================

# (recomendado) usar PNG no header
logo_path = ASSETS_DIR / "icone_bot.ico"
logo_b64 = base64.b64encode(logo_path.read_bytes()).decode("utf-8")

html_header = f"""
<style>
  .header-container {{
    display:flex;
    align-items:flex-start;
    justify-content:space-between;
    background-color:#0b2a4a;
    padding: 14px 28px;
    border-bottom: 2px solid rgba(255,255,255,0.08);
    margin-bottom: 20px;
  }}
  .header-left {{
    display:flex;
    align-items:flex-start;
    gap: 14px;
  }}
  .header-logo img {{
    display: flex;
    align-items: center;      /* centraliza verticalmente */
    justify-content: center;
    height: 100%;
    height: 150px;
    width: auto;
    display:block;
  }}
  .header-title {{
    font-size: 40px;     /* (exemplo) */
    font-weight: 700;
    color: white;
    line-height: 1.1;
    margin-top: 2px;     /* sobe */
  }}
  .header-right {{
    text-align: right;
    color: white;
    font-size: 30px;
    font-weight: 600;
    margin-top: 2px;     /* sobe */
  }}
  .header-right span {{
    display:block;
    font-size: 24px;
    font-weight: 800;
    margin-top: 2px;
  }}
</style>

<div class="header-container">
  <div class="header-left">
    <div class="header-logo">
      <img src="data:image/png;base64,{logo_b64}" />
    </div>
    <div class="header-title">Painel Financeiro Convênios</div>
  </div>

  <div class="header-right">
    Centro Médico:
    <span>{centro}</span>
    <span class="header-ano">2025</span>
  </div>
</div>
"""

# IMPORTANTÍSSIMO: dedent remove a indentação que estava virando "code block"
st.markdown(dedent(html_header), unsafe_allow_html=True)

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
    vis_tabs = st.tabs(["📅 Visão mensal", "📊 Gerais", "💰 Faturado X Pago", "📈 Evolução"])

    with vis_tabs[0]:
        st.markdown("### Visão mensal por convênio")

        # Ano de referência: SEM seletor → ano atual
        ano_ref = 2025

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

        colp1, colp2, colp3 = st.columns([1, 1, 2])
        with colp1:
            mes_ini_topo = st.selectbox("Mês inicial", list(range(1, 13)), index=0, key="vm_geral_mes_ini")
        with colp2:
            mes_fim_topo = st.selectbox("Mês final", list(range(1, 13)), index=11, key="vm_geral_mes_fim")

        if mes_ini_topo > mes_fim_topo:
            st.warning("O mês inicial não pode ser maior que o mês final.")
            st.stop()

        # Usa a função pronta do seu projeto para calcular o geral do período
        df_geral_periodo = build_df_geral(
            data=data,
            ano_ref=ano_ref,
            mes_ini=mes_ini_topo,
            mes_fim=mes_fim_topo
        )

        if df_geral_periodo.empty:
            st.info("Sem dados no período selecionado.")
        else:
            # Totais do período (somando todos os convênios)
            tot_fat = float(df_geral_periodo["Total Faturamento"].sum())
            tot_pag_rem = float(df_geral_periodo["Total Pagamento de Remessas"].sum())
            tot_pag_rec = float(df_geral_periodo["Total Pagamento de Recurso"].sum())
            tot_gmant = float(df_geral_periodo["Total Glosa Mantida"].sum())
            tot_imp = float(df_geral_periodo["Total Imposto"].sum())
            tot_inad_fat = float(df_geral_periodo["Total Inadimplência do Faturamento"].sum())
            tot_inad_rec = float(df_geral_periodo["Total Inadimplência Recurso de Glosa"].sum())

            c1, c2, c3, c4, c5, c6, c7 = st.columns(7)
            c1.metric("Total Faturamento", format_currency_br(tot_fat))
            c2.metric("Total Pagamento de Remessas", format_currency_br(tot_pag_rem))
            c3.metric("Total Pagamento de Recurso", format_currency_br(tot_pag_rec))
            c4.metric("Total Glosa Mantida", format_currency_br(tot_gmant))
            c5.metric("Total Imposto", format_currency_br(tot_imp))
            c6.metric("Total Inadimplência do Faturamento", format_currency_br(tot_inad_fat))
            c7.metric("Total Inadimplência Recurso de Glosa", format_currency_br(tot_inad_rec))

            with st.expander("Ver tabela do geral do período (por convênio)"):
                df_tbl = df_geral_periodo.copy()
                # formata colunas monetárias
                for c in df_tbl.columns:
                    if c != "Convenio":
                        df_tbl[c] = df_tbl[c].apply(format_currency_br)
                st.dataframe(df_tbl, use_container_width=True)

        st.markdown("---")
        st.markdown("### Visão geral mês a mês")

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

    with vis_tabs[1]:
        st.markdown("### Geral")

        # Ano fixo do seu app (mesma regra da Visão mensal)
        ano_ref = 2025

        # Intervalo de meses (opcional, mas bem útil)
        col_a, col_b = st.columns(2)
        with col_a:
            mes_ini = st.selectbox("Mês inicial", list(range(1, 13)), index=0)
        with col_b:
            mes_fim = st.selectbox("Mês final", list(range(1, 13)), index=11)

        if mes_ini > mes_fim:
            st.warning("O mês inicial não pode ser maior que o mês final.")
            st.stop()

        # refs aceitas do período selecionado
        accepted_refs_periodo = make_accepted_refs(ano_ref, mes_ini, ano_ref, mes_fim)

        sheets = (data.get("sheets") or {})

        # -----------------------------
        # Calcula totais por convênio no período
        # -----------------------------
        resumo_geral = []

        for aba, content in sheets.items():
            if aba in EXCLUDED_TABS:
                continue

            headers = content.get("headers") or []
            rows = content.get("rows") or []
            if not headers or not rows:
                continue

            cref = _find_col_name(headers, ["Ref.", "Ref", "Referência", "Competência"])
            crem = _find_col_name(headers, ["Valor na Remessa"])
            cpg = _find_col_name(headers, ["Valor pgto", "Valor Pgto", "Valor pagamento"])
            cpago = _find_col_name(headers, ["Valor pago"])  # pago (recurso)
            cglo = _find_col_name(headers, ["Valor glosado", "Glosa", "Valor glosa"])
            cgmant = _find_col_name(headers, ["Glosa mantida", "Glosa Mantida"])
            cimp = _find_col_name(headers, ["Imposto", "Impostos"])
            cprev = _find_col_name(headers, ["Data Prevista Pgto.", "Data Prevista Pgto", "Data Prevista Pgto"])
            cprev_rec = _find_col_name(
                headers,
                ["Data prevista de pgto recurso", "Data Prevista de Pgto Recurso", "Data prevista pgto recurso"]
            )

            tr = tp = tpago = tgmant = timp = 0.0
            t_inad_fat = 0.0
            t_inad_rec_glosa = 0.0

            for r in rows:
                # filtra pelo período
                if cref and norm_ref(r.get(cref)) not in accepted_refs_periodo:
                    continue

                tr += _to_number(r.get(crem)) if crem else 0.0
                tp += _to_number(r.get(cpg)) if cpg else 0.0
                tpago += _to_number(r.get(cpago)) if cpago else 0.0
                tgmant += _to_number(r.get(cgmant)) if cgmant else 0.0
                timp += _to_number(r.get(cimp)) if cimp else 0.0

                # Inadimplência do Faturamento (vencido)
                if cprev:
                    dt_prev = _to_date(r.get(cprev))
                    if dt_prev and date.today() > dt_prev:
                        v_rem = _to_number(r.get(crem)) if crem else 0.0
                        v_pgto = _to_number(r.get(cpg)) if cpg else 0.0
                        v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                        v_imp  = _to_number(r.get(cimp)) if cimp else 0.0
                        t_inad_fat += (v_rem - v_pgto - v_glos - v_imp)

                # Inadimplência Recurso de Glosa (vencido)
                if cprev_rec:
                    dt_prev_rec = _to_date(r.get(cprev_rec))
                    if dt_prev_rec and date.today() > dt_prev_rec:
                        v_glos = _to_number(r.get(cglo)) if cglo else 0.0
                        v_pago = _to_number(r.get(cpago)) if cpago else 0.0
                        v_gmant = _to_number(r.get(cgmant)) if cgmant else 0.0
                        t_inad_rec_glosa += (v_glos - v_pago - v_gmant)

            # se tudo zerado, não inclui
            if tr == 0 and tp == 0 and tpago == 0 and tgmant == 0 and timp == 0 and t_inad_fat == 0 and t_inad_rec_glosa == 0:
                continue

            resumo_geral.append({
                "Convenio": aba,
                "Total Faturamento": tr,
                "Total Pagamento de Remessas": tp,
                "Total Pagamento de Recurso": tpago,
                "Total Glosa Mantida": tgmant,
                "Total Imposto": timp,
                "Total Inadimplência do Faturamento": t_inad_fat,
                "Total Inadimplência Recurso de Glosa": t_inad_rec_glosa,
            })

        if not resumo_geral:
            st.info("Sem dados no período selecionado.")
            st.stop()

        df_g = pd.DataFrame(resumo_geral)

        # -----------------------------
        # Área para “retirar convênios” do gráfico
        # -----------------------------
        convenios = sorted(df_g["Convenio"].unique().tolist())
        selecionados = st.multiselect(
            "Convênios (desmarque para retirar)",
            options=convenios,
            default=convenios
        )

        df_plot = df_g[df_g["Convenio"].isin(selecionados)].copy()
        if df_plot.empty:
            st.warning("Nenhum convênio selecionado.")
            st.stop()

        # ajuda: colunas formatadas pra tooltip
        for col in df_plot.columns:
            if col != "Convenio":
                df_plot[col + " (fmt)"] = df_plot[col].apply(format_currency_br)

        def graf_bar(titulo: str, col_valor: str):
            # monta um DF só para este gráfico (para calcular % corretamente)
            df_tmp = df_plot[["Convenio", col_valor, f"{col_valor} (fmt)"]].copy()

            total = float(df_tmp[col_valor].sum())
            if total > 0:
                df_tmp["Percentual"] = (df_tmp[col_valor] / total) * 100.0
            else:
                df_tmp["Percentual"] = 0.0

            # formatação BR do percentual
            df_tmp["Percentual (fmt)"] = df_tmp["Percentual"].apply(format_percent_br)

            chart = (
                alt.Chart(df_tmp)
                .mark_bar()
                .encode(
                    x=alt.X("Convenio:N", sort='-y', title="Convênio"),
                    y=alt.Y(
                        f"{col_valor}:Q",
                        title=None,
                        axis=alt.Axis(
                            labelExpr="'R$ ' + replace(replace(replace(format(datum.value, ',.2f'), ',', 'X'), '.', ','), 'X', '.')"
                        ),
                    ),
                    tooltip=[
                        alt.Tooltip("Convenio:N", title="Convênio"),
                        alt.Tooltip(f"{col_valor} (fmt):N", title="Valor"),
                        alt.Tooltip("Percentual (fmt):N", title="% do gráfico"),
                    ],
                )
                .properties(
                    height=350,
                    title=alt.TitleParams(text=titulo, anchor="start", align="left", fontSize=25),
                )
            )

            st.altair_chart(chart, use_container_width=True)



        # -----------------------------
        # Gráficos (em grid)
        # -----------------------------
        c1, c2 = st.columns(2)
        with c1:
            graf_bar("Total Faturamento", "Total Faturamento")
            graf_bar("Total Pagamento de Remessas", "Total Pagamento de Remessas")
            graf_bar("Total Pagamento de Recurso", "Total Pagamento de Recurso")

        with c2:
            graf_bar("Total Glosa Mantida", "Total Glosa Mantida")
            graf_bar("Total Imposto", "Total Imposto")
            graf_bar("Total Inadimplência do Faturamento", "Total Inadimplência do Faturamento")

        # último gráfico centralizado
        sp1, mid, sp2 = st.columns([1, 2, 1])
        with mid:
            graf_bar("Total Inadimplência Recurso de Glosa", "Total Inadimplência Recurso de Glosa")

    with vis_tabs[2]:
        st.markdown("### 💰 Faturado X Pago — Comparativo por convênio")

        ano_ref = 2025

        col_a, col_b = st.columns(2)
        with col_a:
            mes_ini = st.selectbox("Mês inicial", list(range(1, 13)), index=0, key="fxp_mes_ini")
        with col_b:
            mes_fim = st.selectbox("Mês final", list(range(1, 13)), index=11, key="fxp_mes_fim")

        if mes_ini > mes_fim:
            st.warning("O mês inicial não pode ser maior que o mês final.")
            st.stop()

        # (B) usa a função “limpa”
        df_g = build_df_geral(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)

        if df_g.empty:
            st.info("Sem dados no período selecionado.")
            st.stop()

        # remover/selecionar convênios
        convenios = sorted(df_g["Convenio"].unique().tolist())
        selecionados = st.multiselect(
            "Convênios no gráfico (desmarque para retirar)",
            options=convenios,
            default=convenios,
            key="fxp_convenios"
        )
        df_plot = df_g[df_g["Convenio"].isin(selecionados)].copy()
        if df_plot.empty:
            st.warning("Nenhum convênio selecionado.")
            st.stop()

        # ====== DEFINA AQUI O QUE É “PAGO” ======
        # Se você quiser “pago efetivo” como Remessas + Recurso, deixe assim:
        df_plot["Pago"] = df_plot["Total Pagamento de Remessas"] + df_plot["Total Pagamento de Recurso"]

        # Se quiser “pago efetivo” apenas remessas, comente a linha acima e use:
        # df_plot["Pago"] = df_plot["Total Pagamento de Remessas"]

        df_plot["Faturado"] = df_plot["Total Faturamento"]

        # gap e percentual
        df_plot["Gap"] = df_plot["Faturado"] - df_plot["Pago"]

        def _safe_pct(pago: float, faturado: float) -> float:
            if faturado and faturado != 0:
                return (pago / faturado) * 100.0
            return 0.0

        df_plot["% Pago sobre Faturado"] = df_plot.apply(
            lambda r: _safe_pct(float(r["Pago"]), float(r["Faturado"])),
            axis=1
        )

        # colunas formatadas pro tooltip (BR)
        df_plot["Faturado (fmt)"] = df_plot["Faturado"].apply(format_currency_br)
        df_plot["Pago (fmt)"] = df_plot["Pago"].apply(format_currency_br)
        df_plot["Gap (fmt)"] = df_plot["Gap"].apply(format_currency_br)
        df_plot["% Pago (fmt)"] = df_plot["% Pago sobre Faturado"].apply(format_percent_br)

        # dados “longos” para barra agrupada
        df_long = df_plot.melt(
            id_vars=["Convenio", "Faturado (fmt)", "Pago (fmt)", "Gap (fmt)", "% Pago (fmt)"],
            value_vars=["Faturado", "Pago"],
            var_name="Tipo",
            value_name="Valor"
        )

        # gráfico: barras agrupadas + tooltip completo
        chart = (
            alt.Chart(df_long)
            .mark_bar()
            .encode(
                x=alt.X("Convenio:N", title="Convênios", sort="-y"),
                xOffset=alt.XOffset("Tipo:N"),
                y=alt.Y("Valor:Q", title="Valores (R$)"),
                color=alt.Color("Tipo:N", title=""),
                tooltip=[
                    alt.Tooltip("Convenio:N", title="Convênio"),
                    alt.Tooltip("Faturado (fmt):N", title="Faturado (R$)"),
                    alt.Tooltip("Pago (fmt):N", title="Pago (R$)"),
                    alt.Tooltip("Gap (fmt):N", title="Diferença (Gap)"),
                    alt.Tooltip("% Pago (fmt):N", title="% Pago/Faturado"),
                ],
            )
            .properties(height=420)
        )

        st.altair_chart(chart, use_container_width=True)

        # opcional: tabela de apoio (se quiser enxergar os números)
        with st.expander("Ver tabela de cálculo (Faturado, Pago, Gap, %)"):
            st.dataframe(
                df_plot[["Convenio", "Faturado", "Pago", "Gap", "% Pago sobre Faturado"]]
                .sort_values("Faturado", ascending=False),
                use_container_width=True
            )
    
    with vis_tabs[3]:
        st.markdown("### 📈 Evolução do faturamento mensal por convênio")

        ano_ref = 2025  # mantém sua regra fixa do app

        col_a, col_b = st.columns(2)
        with col_a:
            mes_ini = st.selectbox("Mês inicial", list(range(1, 13)), index=0, key="ev_mes_ini")
        with col_b:
            mes_fim = st.selectbox("Mês final", list(range(1, 13)), index=11, key="ev_mes_fim")

        if mes_ini > mes_fim:
            st.warning("O mês inicial não pode ser maior que o mês final.")
            st.stop()

        df_ev = build_df_evolucao_faturamento(data=data, ano_ref=ano_ref, mes_ini=mes_ini, mes_fim=mes_fim)

        if df_ev.empty:
            st.info("Sem dados no período selecionado.")
            st.stop()

        # filtro de convênio (você pode deixar 1 convênio por vez, ou comparar vários)
        convenios = sorted(df_ev["Convenio"].unique().tolist())

        # (A) Se quiser comparar vários convênios (linhas distintas):
        selecionados = st.multiselect(
            "Convênios no gráfico (desmarque para retirar)",
            options=convenios,
            default=convenios,
            key="ev_convenios"
        )

        # (B) Se você preferir APENAS 1 convênio por vez (descomente e comente o multiselect):
        # selecionados = [st.selectbox("Convênio", options=convenios, key="ev_convenio_unico")]

        df_plot = df_ev[df_ev["Convenio"].isin(selecionados)].copy()
        if df_plot.empty:
            st.warning("Nenhum convênio selecionado.")
            st.stop()

        # eixo X ordenado (como string YYYY-MM já ordena certo)
        # mas vamos garantir como ordinal:
        x_enc = alt.X("Competencia:O", title="Competência", sort=None)

        chart = (
            alt.Chart(df_plot)
            .mark_line(point=True)
            .encode(
                x=x_enc,
                y=alt.Y(
                    "Faturamento:Q",
                    title="Faturamento (R$)",
                    axis=alt.Axis(
                        labelExpr="'R$ ' + replace(replace(replace(format(datum.value, ',.2f'), ',', 'X'), '.', ','), 'X', '.')"
                    ),
                ),
                color=alt.Color("Convenio:N", title="Convênio"),
                tooltip=[
                    alt.Tooltip("Convenio:N", title="Convênio"),
                    alt.Tooltip("Mes:N", title="Mês"),
                    alt.Tooltip("Faturamento (fmt):N", title="Faturado (R$)"),
                ],
            )
            .properties(height=480)
        )

        st.altair_chart(chart, use_container_width=True)

        with st.expander("Ver tabela (apoio)"):
            st.dataframe(
                df_plot[["Convenio", "Mes", "Faturamento"]].sort_values(["Convenio", "Mes"]),
                use_container_width=True
            )
