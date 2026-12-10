# Pulso Econômico Brasil — Storytelling com Dados (2015–2026)

Aplicação web interativa desenvolvida em **Python + Plotly Dash** para storytelling com dados sobre **Economia, Inflação, Juros e Mercado de Trabalho no Brasil (2015–2026)**, combinando dados oficiais em tempo real das APIs do **Banco Central do Brasil (BCB SGS)** e do **IBGE (PNAD Contínua Trimestral, Localidades e Malhas GeoJSON)** com **persistência em banco SQLite**.

---

## Sumário

1. [Visão Geral e Narrativa (4 Atos)](#1-visão-geral-e-narrativa-4-atos)
2. [Diferenciais Técnicos Implementados](#2-diferenciais-técnicos-implementados)
3. [Fontes de Dados Oficiais (APIs)](#3-fontes-de-dados-oficiais-apis)
4. [Arquitetura da Aplicação](#4-arquitetura-da-aplicação)
5. [Execução Local](#5-execução-local)
6. [Entrega no GitHub e Deploy na Plotly Cloud](#6-entrega-no-github-e-deploy-na-plotly-cloud)
7. [Documentação do Projeto (Tópicos da Seção 4.3 do Edital)](#7-documentação-do-projeto-tópicos-da-seção-43-do-edital)
8. [Modelo de E-mail para Autorização do Professor](#8-modelo-de-e-mail-para-autorização-do-professor)

---

## 1. Visão Geral e Narrativa (4 Atos)

O dashboard conduz o leitor por uma jornada estruturada em quatro atos interativos, acompanhados por **5 KPIs executivos** com variação acumulada em 12 meses e **insights narrativos gerados dinamicamente** conforme os filtros aplicados:

- **Ato 1 — O Pulso Macroeconômico:** Evolução da Taxa Selic (% a.a.), IPCA 12 meses (%) e **Juro Real ex-post** (Equação de Fisher) com marcos históricos anotados (Recessão 2015–16, Pandemia COVID-19 e Ciclo de Aperto Monetário), além da relação entre desocupação nacional, rendimento real e série auxiliar alternável (**IBC-Br** ou **Dólar USD/BRL**).
- **Ato 2 — O Brasil em 27 Realidades:** Mapa coroplético oficial dos 27 estados brasileiros (sem dependência de provedores de mapas externos) sincronizado via **cross-filtering** com um ranking regional colorido com paleta acessível e um **Card Raio-X do Estado Selecionado**.
- **Ato 3 — Uma Década em Movimento:** Animação interativa no estilo *Gapminder* cruzando **Taxa de Desocupação (%) × Rendimento Médio Real (R$) × População Ocupada** trimestre a trimestre entre 2015 e 2026, ao lado de um **Comparador Multi-Estado** (até 7 UFs simultâneas contra a média nacional).
- **Ato 4 — Onde Está o Emprego & Base Explorável:** Radiografia dos **10 setores econômicos** da PNAD Contínua (Brasil e 5 Macrorregiões) em quadrantes de geração de vagas versus remuneração média, além de **tabela interativa** com ordenação/busca e **exportação CSV** do recorte filtrado.

---

## 2. Diferenciais Técnicos Implementados

- **7 visualizações interativas** em Plotly (superando o mínimo de 3 exigido), com callbacks reativos em cadeia.
- **Integração com APIs oficiais ao vivo** (`api.bcb.gov.br` e `servicodados.ibge.gov.br`) com botão de atualização sob demanda na interface.
- **Armazenamento e cache em SQLite (`data/economia_brasil.db`)**: boot instantâneo sem depender de latência externa e **fallback offline garantido** em caso de indisponibilidade das APIs, com detecção automática de diretório gravável (`/data` na Plotly Cloud -> diretório local -> `/tmp`).
- **Animação temporal suave** com eixos fixos para leitura fidedigna de trajetórias estaduais.
- **Design editorial responsivo e acessível:** Modo Claro e Modo Escuro alternáveis, tipografia `Plus Jakarta Sans` + `JetBrains Mono` (algarismos tabulares) e paleta de cores segura para daltonismo (*Okabe-Ito*).

---

## 3. Fontes de Dados Oficiais (APIs)

| Origem | Endpoint / Tabela / Série | Indicadores Extraídos | Granularidade |
| :--- | :--- | :--- | :--- |
| **BCB SGS** | Séries `4189`, `433`, `13522`, `3698` | Selic anualizada, IPCA mensal, IPCA 12m, Câmbio USD/BRL | Mensal (2015–2026) |
| **BCB SGS** | Séries `24369`, `24381`, `1619`, `24364` | Desocupação Brasil, Rendimento real, Salário mínimo, IBC-Br | Mensal (2015–2026) |
| **IBGE Localidades** | `/api/v1/localidades/estados` | Códigos, siglas, nomes e macrorregiões das 27 UFs | Estático (27 UFs) |
| **IBGE Malhas** | `/api/v3/malhas/paises/BR` (`intrarregiao=UF`) | Polígonos GeoJSON das 27 UFs (`properties.codarea`) | Estático (27 UFs) |
| **IBGE Agregados v3** | Tabela `4099` (vars `4099`, `4118`) | Taxa de desocupação e taxa composta de subutilização por UF | Trimestral (2015 T1–2026 T3) |
| **IBGE Agregados v3** | Tabela `5439` (var `5932`) | Rendimento médio mensal real habitual no trabalho principal por UF | Trimestral (2015 T1–2026 T3) |
| **IBGE Agregados v3** | Tabela `8529` (var `12466`) | Taxa de informalidade por UF | Trimestral (2015 T4–2026 T3) |
| **IBGE Agregados v3** | Tabelas `5434` (`4090`) e `5442` (`5932`) | Pessoas ocupadas e rendimento real por setor (Brasil e Regiões) | Trimestral (2015 T1–2026 T3) |

---

## 4. Arquitetura da Aplicação

```mermaid
flowchart LR
    BCB["API Banco Central (SGS)"] --> API["src/api_client.py"]
    IBGE["APIs IBGE (PNAD, Malhas, Localidades)"] --> API
    API -->|"Seed CLI / Botão Sync ao Vivo"| DB[("SQLite<br/>economia_brasil.db")]
    DB --> SVC["src/data_service.py<br/>(KPIs, Juro Real, Insights)"]
    SVC --> CHARTS["src/charts.py<br/>(7 Builders Plotly Light/Dark)"]
    SVC --> CB["src/callbacks.py<br/>(Cross-filtering, CSV, Sync)"]
    CHARTS --> CB
    LAYOUT["src/layout.py + assets/style.css"] --> APP["app.py (Dash + Flask)"]
    CB --> APP
```

### Estrutura de Pastas

```text
vis-dados/
├── app.py                   # Entrypoint Dash (`app` e `server = app.server`)
├── requirements.txt         # Dependências enxutas para Plotly Cloud
├── requirements-dev.txt     # Dependências de desenvolvimento e testes (inclui pytest)
├── assets/style.css         # Sistema de design Light/Dark e responsividade
├── data/economia_brasil.db  # Banco SQLite populado (seed/fallback offline)
├── scripts/seed_db.py       # Script CLI para atualizar o banco SQLite
├── src/
│   ├── config.py            # URLs, paletas acessíveis, tokens de tema e marcos
│   ├── database.py          # Schema SQLite e resolução segura de caminho gravável
│   ├── api_client.py        # Clientes HTTP com retries e parsing defensivo
│   ├── data_service.py      # Indicadores derivados, insights e orquestração de sync
│   ├── charts.py            # 7 funções puras de visualização Plotly
│   ├── layout.py            # Estrutura da página em 4 atos
│   └── callbacks.py         # Callbacks reativos e exportação CSV
└── tests/test_app.py        # Testes automatizados (pytest)
```

---

## 5. Execução Local

### Windows (PowerShell)

```powershell
# 1. Criar e ativar ambiente virtual Python 3.12+
python -m venv .venv
.venv\Scripts\Activate.ps1
# Se o PowerShell bloquear a execução de scripts, execute uma vez:
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# 2. Instalar dependências (incluindo pytest para os testes)
python -m pip install -r requirements-dev.txt

# 3. (Opcional) Atualizar o SQLite com os dados mais recentes do IBGE e BCB
python scripts/seed_db.py

# 4. Executar testes automatizados
python -m pytest -v tests/test_app.py

# 5. Iniciar o servidor Dash
python app.py
# Acesse http://127.0.0.1:8050
```

### Linux / macOS (Bash/Zsh)

```bash
# 1. Criar e ativar ambiente virtual Python 3.12+
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependências (incluindo pytest para os testes)
pip install -r requirements-dev.txt

# 3. (Opcional) Atualizar o SQLite com os dados mais recentes do IBGE e BCB
python scripts/seed_db.py

# 4. Executar testes automatizados
python -m pytest -v tests/test_app.py

# 5. Iniciar o servidor Dash
python app.py
# Acesse http://127.0.0.1:8050
```

---

## 6. Entrega no GitHub e Deploy na Plotly Cloud

### Subindo para o GitHub

```bash
git remote add origin https://github.com/SEU_USUARIO/pulso-economico-brasil-dash.git
git push -u origin main
```

> Certifique-se de manter `data/economia_brasil.db` no repositório (~652 KiB) para que o deploy na Plotly Cloud funcione imediatamente mesmo que alguma API governamental sofra instabilidade temporária.

### Publicando na Plotly Cloud (`cloud.plotly.com`)

1. Acesse [https://cloud.plotly.com/](https://cloud.plotly.com/) e faça login na sua conta.
2. Clique em **Publish / New App**.
3. Conecte o repositório do GitHub ou envie a pasta do projeto (excluindo `.venv/` e `__pycache__/`).
4. Confirme que o arquivo principal é `app.py` e o arquivo de dependências é `requirements.txt`.
5. Após o build, acesse a URL pública gerada e teste os filtros, o mapa clicável, a animação e o botão **"Atualizar Dados ao Vivo"**.

---

## 7. Documentação do Projeto (Tópicos da Seção 4.3 do Edital)

### 7.1 Contextualização
O acompanhamento da economia brasileira frequentemente ocorre de forma fragmentada: relatórios de inflação e taxa Selic ficam isolados das estatísticas estaduais de desocupação, informalidade e renda. Este projeto integra séries macroeconômicas do Banco Central do Brasil e microdados agregados da PNAD Contínua do IBGE em uma narrativa única de *storytelling* com dados cobrindo mais de uma década (2015–2026).

### 7.2 Descrição do Problema
A aplicação atende aos seguintes requisitos funcionais:
- Centralizar indicadores monetários (Selic, IPCA, Juro Real, Câmbio, IBC-Br) e trabalhistas (Desocupação, Renda Real, Informalidade, Subutilização e Ocupação Setorial) em um painel único.
- Permitir filtragem global por intervalo de anos, macrorregiões e trimestre de referência.
- Possibilitar exploração geográfica interativa nos 27 estados com *cross-filtering* por clique no mapa.
- Comparar múltiplos estados ao longo do tempo e investigar a evolução animada entre desocupação e renda.
- Suportar atualização ao vivo via APIs oficiais com persistência em SQLite, alternância de tema claro/escuro e exportação de dados filtrados em CSV.

### 7.3 Proposta de Solução e Implementação
Adotou-se uma arquitetura modular em camadas (`api_client` -> `database` -> `data_service` -> `charts` -> `layout`/`callbacks`). Os dados são previamente ingeridos no SQLite (`data/economia_brasil.db`), evitando chamadas HTTP bloqueantes na inicialização do servidor web e garantindo disponibilidade offline. A interface foi construída com `Dash` + `Dash Bootstrap Components` e estilizada com CSS customizado responsivo, adotando paletas seguras para daltonismo e separação em 4 atos narrativos.

### 7.4 Dificuldades e Limitações
- **Lacuna de séries no IBGE durante a pandemia:** A tabela `5436` (rendimento por UF e sexo) apresenta ausência de registros entre 2020 T2 e 2022 T1. O problema foi superado utilizando a tabela `5439` (rendimento por UF e posição na ocupação), que possui série contínua nos 47 trimestres de 2015 a 2026.
- **Colisão de identificadores territoriais no IBGE:** Na API Agregados v3, Brasil (`N1`) e Região Norte (`N2`) compartilham `id = "1"`. A camada de ingestão passou a prefixar `localidade_id` com o nível (`N1-1`, `N2-1`..`N2-5`), eliminando sobrescritas no banco.
- **Dupla contagem setorial:** Na classificação `888` da PNAD, *Indústria de transformação* (`60031`) é subconjunto de *Indústria geral* (`47948`). O parser filtra explicitamente códigos agregados ou sobrepostos, mantendo 10 setores mutuamente exclusivos.
- **Limitação conhecida:** Os dados setoriais detalhados na API foram consolidados para Brasil e 5 Regiões (não por UF individual) para manter o volume de requisições enxuto e o banco abaixo de 1 MiB.

### 7.5 Conclusão
A solução entrega integralmente os requisitos obrigatórios (Python 3, Plotly Dash, mínimo de 3 visualizações superado com 7 gráficos, callbacks interativos, filtragem multifatorial, versionamento em Git e estrutura pronta para Plotly Cloud) e incorpora diferenciais avançados como integração dupla de APIs ao vivo, persistência SQLite com fallback seguro, animação temporal, *cross-filtering* e design acessível Claro/Escuro.