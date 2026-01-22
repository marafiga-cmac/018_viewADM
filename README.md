📊 Gráfico Administrativo 018

Painel Financeiro de Convênios (Streamlit + Google Sheets)

Este projeto é uma aplicação Streamlit desenvolvida para análise financeira de convênios médicos, permitindo consolidar dados diretamente do Google Sheets, gerar um JSON estruturado único e apresentar visões gerenciais, comparativos e gráficos interativos.

O sistema foi projetado para uso administrativo/financeiro, com foco em faturamento, pagamentos, glosas, impostos e inadimplência, oferecendo uma visão clara por convênio, período e centro médico.

🎯 Objetivo do Projeto

Centralizar dados financeiros de convênios médicos

Automatizar a leitura de planilhas do Google Sheets

Padronizar os dados em um único JSON estruturado

Fornecer indicadores financeiros confiáveis

Facilitar a tomada de decisão administrativa

🏥 Centros Médicos Suportados

CMAC

CMAP

Cada centro médico possui sua própria planilha no Google Sheets e seus dados são tratados de forma independente.

🧩 Funcionalidades Principais
🔐 Autenticação Google

Upload do client_secret.json

OAuth automático

Token salvo localmente em cache (.oauth_cache)

Reutilização de credenciais sem nova autenticação

🔄 Integração com Google Sheets

Leitura automática das planilhas

Cabeçalho padrão na linha 10

Ignora abas administrativas/configuráveis

Conversão completa para JSON estruturado

📁 Apenas um JSON ativo por vez, evitando inconsistências.

📂 Estrutura do JSON Gerado
{
  "centro": "CMAC",
  "spreadsheetId": "...",
  "generated_at": "2025-01-22T10:30:00",
  "sheets": {
    "Convenio X": {
      "headers": [...],
      "rows": [...]
    }
  }
}

📊 Abas do Painel
📅 1. Visão Mensal

Filtro por período (mês inicial → mês final)

Totais consolidados do período:

Faturamento

Pagamento de remessas

Pagamento de recurso

Glosa mantida

Impostos

Inadimplência

Detalhamento mês a mês, com tabelas e métricas

📊 2. Gerais

Totais por convênio no período selecionado

Gráficos de barras:

Total Faturamento

Total Pago

Glosa Mantida

Imposto

Inadimplência

Percentual de cada convênio no gráfico

Possibilidade de remover convênios do gráfico

💰 3. Faturado X Pago

Comparação direta por convênio:

Valor Faturado

Valor Pago

Gap financeiro

% pago sobre faturado

Gráfico de barras agrupadas

Tooltip completo com valores formatados

📈 4. Evolução

Gráfico de linhas

Evolução mensal do faturamento

Uma linha por convênio

Comparação entre convênios ao longo do tempo

Tooltip com:

Convênio

Mês

Valor faturado

🧠 Regras Financeiras Implementadas

Conversão automática de valores BR/US

Cálculo de inadimplência baseado em:

Data prevista de pagamento

Valores pagos, glosados e impostos

Suporte a múltiplos formatos de competência:

01/2025, jan/25, janeiro-2025, etc.

Padronização de moeda brasileira (R$)

🛠️ Tecnologias Utilizadas

Python 3

Streamlit

Pandas

Altair

Google Sheets API

OAuth 2.0

JSON estruturado

HTML/CSS customizado (header)

📁 Estrutura de Pastas
📦 projeto
 ┣ 📂 assets
 ┃ ┗ icone_bot.ico
 ┣ 📂 json_data
 ┃ ┗ dados_cmac.json
 ┣ 📂 .oauth_cache
 ┃ ┣ client_secret.json
 ┃ ┗ token.json
 ┣ appADM.py
 ┗ README.md

▶️ Como Executar
pip install -r requirements.txt
streamlit run appADM.py


Selecione o Centro Médico

Envie o client_secret.json

Clique em Atualizar dados

Explore os gráficos e relatórios

🔒 Segurança

Nenhuma credencial é versionada

Tokens armazenados apenas localmente

Acesso somente leitura às planilhas

📌 Observações Importantes

O projeto sempre mantém um único JSON válido

O ano de referência está fixado (ex: 2025)

Estrutura preparada para expansão futura:

Novos centros

Novas métricas

Exportações

👨‍💻 Autor

Projeto desenvolvido por Vinicius Marafiga
Sistema administrativo financeiro focado em convênios médicos.
