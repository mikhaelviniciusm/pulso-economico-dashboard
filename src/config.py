"""Configurações centrais, endpoints oficiais, paletas acessíveis e marcos históricos."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SEED_DB_PATH = BASE_DIR / "data" / "economia_brasil.db"
CLOUD_PERSISTENT_DIR = Path("/data")

START_YEAR = 2015
END_YEAR = 2026
BCB_START_DATE = "01/01/2015"
BCB_END_DATE = "31/12/2026"
IBGE_PERIOD_RANGE = "201501-202604"

HTTP_TIMEOUT_SECONDS = 25
HTTP_MAX_RETRIES = 2
USER_AGENT = "PulsoEconomicoBrasil-Dash/1.0 (Unichristus-VisDados-2026)"

# Séries temporais oficiais do Banco Central do Brasil (SGS)
BCB_SERIES: dict[str, tuple[str, str]] = {
    "selic": ("4189", "Taxa Selic anualizada (% a.a.)"),
    "ipca_mensal": ("433", "IPCA mensal (%)"),
    "ipca_12m": ("13522", "IPCA acumulado 12 meses (%)"),
    "dolar": ("3698", "Câmbio USD/BRL venda (R$)"),
    "desocupacao_br": ("24369", "Taxa de desocupação Brasil — PNAD (%)",),
    "rendimento_br": ("24381", "Rendimento médio real habitual Brasil (R$)"),
    "salario_minimo": ("1619", "Salário mínimo nominal (R$)"),
    "ibc_br": ("24364", "IBC-Br dessazonalizado (índice)"),
}

# Endpoints oficiais do IBGE
IBGE_ESTADOS_URL = "https://servicodados.ibge.gov.br/api/v1/localidades/estados"
IBGE_GEOJSON_URL = (
    "https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR"
    "?formato=application/vnd.geo+json&qualidade=minima&intrarregiao=UF"
)

# Agregados v3 da PNAD Contínua Trimestral (IBGE)
IBGE_UF_ENDPOINTS: dict[str, str] = {
    "desocupacao": (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/4099/periodos/{IBGE_PERIOD_RANGE}"
        "/variaveis/4099?localidades=N3[all]"
    ),
    "subutilizacao": (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/4099/periodos/{IBGE_PERIOD_RANGE}"
        "/variaveis/4118?localidades=N3[all]"
    ),
    "rendimento_real": (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/5439/periodos/{IBGE_PERIOD_RANGE}"
        "/variaveis/5932?localidades=N3[all]"
    ),
    "informalidade": (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/8529/periodos/{IBGE_PERIOD_RANGE}"
        "/variaveis/12466?localidades=N3[all]"
    ),
    "ocupados_mil": (
        f"https://servicodados.ibge.gov.br/api/v3/agregados/5434/periodos/{IBGE_PERIOD_RANGE}"
        "/variaveis/4090?localidades=N3[all]&classificacao=888[47946]"
    ),
}

IBGE_SECTOR_OCCUPIED_URL = (
    f"https://servicodados.ibge.gov.br/api/v3/agregados/5434/periodos/{IBGE_PERIOD_RANGE}"
    "/variaveis/4090?localidades=N1[all]|N2[all]&classificacao=888[all]"
)
IBGE_SECTOR_INCOME_URL = (
    f"https://servicodados.ibge.gov.br/api/v3/agregados/5442/periodos/{IBGE_PERIOD_RANGE}"
    "/variaveis/5932?localidades=N1[all]|N2[all]&classificacao=888[all]"
)

# 10 setores mutuamente exclusivos da classificação 888 (exclui Total 47946,
# Indústria de transformação 60031 por ser subconjunto de 47948 e Mal definidas 60033)
SECTOR_LABELS: dict[str, str] = {
    "47947": "Agropecuária & Pesca",
    "47948": "Indústria Geral",
    "47949": "Construção Civil",
    "47950": "Comércio & Reparação",
    "56622": "Transporte & Armazenagem",
    "56623": "Alojamento & Alimentação",
    "56624": "TI, Finanças & Serviços Prof.",
    "60032": "Adm. Pública, Saúde & Educação",
    "56627": "Outros Serviços",
    "56628": "Serviços Domésticos",
}

SECTOR_SHORT_LABELS: dict[str, str] = {
    "47947": "Agropecuária",
    "47948": "Indústria",
    "47949": "Construção",
    "47950": "Comércio",
    "56622": "Transporte",
    "56623": "Aloj. & Alim.",
    "56624": "TI & Finanças",
    "60032": "Adm. Púb./Saúde/Ed.",
    "56627": "Outros Serv.",
    "56628": "Domésticos",
}

REGION_ORDER = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]

# Paleta Okabe-Ito editorial acessível para daltonismo
REGION_COLORS: dict[str, str] = {
    "Norte": "#15803D",
    "Nordeste": "#D97706",
    "Centro-Oeste": "#9333EA",
    "Sudeste": "#0E5A7A",
    "Sul": "#C2410C",
}

DEFAULT_COMPARE_UFS = ["CE", "SP", "DF", "BA", "SC"]
DEFAULT_SELECTED_UF = "CE"

UF_METRIC_META: dict[str, dict[str, object]] = {
    "desocupacao": {
        "label": "Taxa de Desocupação (%)",
        "short": "Desocupação",
        "unit": "%",
        "fmt": ".1f",
        "colorscale": "YlOrRd",
        "reverse_scale": False,
        "higher_is_better": False,
    },
    "rendimento_real": {
        "label": "Rendimento Médio Real (R$)",
        "short": "Renda Real",
        "unit": "R$",
        "fmt": ",.0f",
        "colorscale": "Tealgrn",
        "reverse_scale": False,
        "higher_is_better": True,
    },
    "informalidade": {
        "label": "Taxa de Informalidade (%)",
        "short": "Informalidade",
        "unit": "%",
        "fmt": ".1f",
        "colorscale": "OrRd",
        "reverse_scale": False,
        "higher_is_better": False,
    },
    "subutilizacao": {
        "label": "Subutilização da Força de Trabalho (%)",
        "short": "Subutilização",
        "unit": "%",
        "fmt": ".1f",
        "colorscale": "YlOrBr",
        "reverse_scale": False,
        "higher_is_better": False,
    },
}

HISTORICAL_MILESTONES = [
    {
        "x0": "2015-04-01",
        "x1": "2016-12-01",
        "label": "Recessão 15–16",
        "y_anchor": 1.02,
    },
    {
        "x0": "2020-03-01",
        "x1": "2021-06-01",
        "label": "COVID-19",
        "y_anchor": 1.02,
    },
    {
        "x0": "2021-08-01",
        "x1": "2023-07-01",
        "label": "Aperto monetário",
        "y_anchor": 1.02,
    },
]

THEME_TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "paper_bg": "rgba(0,0,0,0)",
        "plot_bg": "rgba(0,0,0,0)",
        "text": "#0F172A",
        "muted": "#64748B",
        "grid": "rgba(15, 23, 42, 0.08)",
        "zero_line": "rgba(15, 23, 42, 0.22)",
        "primary": "#0E5A7A",
        "accent": "#C2410C",
        "emerald": "#15803D",
        "amber": "#B45309",
        "secondary_line": "#475569",
        "band": "rgba(15, 23, 42, 0.04)",
        "band_border": "rgba(15, 23, 42, 0.14)",
        "geo_border": "#FFFFFF",
        "hover_bg": "#0F172A",
        "hover_text": "#F8FAFC",
    },
    "dark": {
        "paper_bg": "rgba(0,0,0,0)",
        "plot_bg": "rgba(0,0,0,0)",
        "text": "#F1F5F9",
        "muted": "#94A3B8",
        "grid": "rgba(241, 245, 249, 0.08)",
        "zero_line": "rgba(241, 245, 249, 0.20)",
        "primary": "#38BDF8",
        "accent": "#FB923C",
        "emerald": "#34D399",
        "amber": "#FBBF24",
        "secondary_line": "#94A3B8",
        "band": "rgba(241, 245, 249, 0.045)",
        "band_border": "rgba(241, 245, 249, 0.14)",
        "geo_border": "#14171E",
        "hover_bg": "#1B1F2A",
        "hover_text": "#F1F5F9",
    },
}

GOOGLE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500;600&"
    "family=Geist:wght@400;500;600;700&display=swap"
)
