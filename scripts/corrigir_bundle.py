"""Aplica as correções de conteúdo da revisão de 08/12/2026 ao dados/bundle.json.

Uso (na pasta do projeto):
    python scripts/corrigir_bundle.py

O script é idempotente: rodar duas vezes produz o mesmo resultado. Cada
correção registra de onde veio (ficha do Anexo J, Anexo B, Anexo C ou
Anexo L da NA-101, 5ª edição, PDF de 13/04/2026). Grava dados/bundle.json
(compacto) e dados/bundle-legivel.json (indentado), sempre em sincronia.
"""
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ARQ = BASE / "dados" / "bundle.json"
ARQ_LEGIVEL = BASE / "dados" / "bundle-legivel.json"

TIERS = ["MICRO", "PEQUENO", "MEDIO", "GRANDE", "EXTRAORDINARIO"]

# --------------------------------------------------------------------------
# Metadados, UFRPB e parâmetros do Anexo L
# --------------------------------------------------------------------------
META = {
    "norma": "NA-101, 5ª edição (Sudema/Copam)",
    "norma_pdf_data": "2026-04-13",
    "norma_url": "https://sudema.pb.gov.br/institucional/copam-1/normas-administrativas/na-101-5o-edicao.pdf/view",
    "legislacao": [
        "Decreto Estadual nº 41.560/2021 (prazos de validade das licenças)",
        "Lei Federal nº 15.190/2025 (Lei Geral do Licenciamento Ambiental: LAU, LOC, LAE e prazos)",
        "Lei Federal nº 15.300/2025",
    ],
    "revisao_dados": "2026-12-29",
    "versao": "2026.12.29.2",
}

UFRPB = {
    "fonte": "Tabela UFR-PB da SEFAZ-PB (sefaz.pb.gov.br/info/indices-e-tabelas/ufr-pb), consulta em 29/12/2026. Dezembro/2026 e janeiro/2027 conferidos na Portaria SEFAZ nº 268/2026",
    "valores": {
        "2025-12": 71.31,
        "2026-01": 71.44, "2026-02": 71.67, "2026-03": 71.91, "2026-04": 72.41,
        "2026-05": 73.05, "2026-06": 73.54, "2026-07": 73.96, "2026-08": 74.08,
        "2026-09": 74.13, "2026-10": 74.13, "2026-11": 74.50, "2026-12": 74.61,
        "2027-01": 74.88,
    },
    "nao_verificados": [],
}

# Aviso jurídico por grupo: a atividade continua na NA-101, mas a cobrança é controversa.
AVISO_JURIDICO_GRUPO = {
    "Sistema de Telecomunicações": "Em dezembro de 2024, o STF declarou inconstitucionais as regras da Paraíba que exigem licenciamento ambiental para telecomunicações (ADI 7621). A NA-101 ainda traz esta atividade, por isso o simulador mostra o valor. Antes de protocolar ou pagar, confirme com a Sudema se a licença é exigida.",
}

PARAMETROS = {
    "deslocamento": [
        {"ate_km": 50, "pct": 0, "rotulo": "Até 50 km da sede da Sudema (ou da regional que conduz o processo), sem acréscimo"},
        {"ate_km": 150, "pct": 0.15, "rotulo": "De 51 a 150 km, acréscimo de 15%"},
        {"ate_km": 300, "pct": 0.25, "rotulo": "De 151 a 300 km, acréscimo de 25%"},
        {"ate_km": None, "pct": 0.35, "rotulo": "Acima de 300 km, acréscimo de 35%"},
    ],
    "deslocamento_por_km": 0.031,
    "publicacao_ufrpb": 1.5,
    "publicacao_padrao": 2,
    "fator_unificacao_lo": 1.10,
    "desconto_habitacao_social": 0.5,
    "desconto_prorrogacao_li": 0.5,
    "eia": {"FCQ": 0.0155, "P1": 2, "FCHT": 1.5, "P2": 1.5, "THT_min": 100},
    "razao_social": {"MICRO": 4, "PEQUENO": 6, "MEDIO": 8, "GRANDE": 10, "EXTRAORDINARIO": 12},
    "certidao": 1,
    "rural": {
        "relocacao": {"faixas": [[50, 10], [100, 15], [200, 20], [600, 30]], "incremento_100ha": 5, "isencao_familiar": True},
        "prada": {"faixas": [[50, 6], [100, 12], [200, 18], [600, 24]], "incremento_100ha": 2, "isencao_familiar": False},
        "cra": {"faixas": [[50, 6], [100, 12], [200, 18], [600, 24]], "incremento_100ha": 2, "isencao_familiar": False},
        "cancelamento": {"fixo": 1, "isencao_familiar": True},
        "limite_familiar_ha": 50,
    },
    "monitoramento": [
        {"key": "prad", "label": "Relatório de acompanhamento do PRAD", "pct": 0.30, "base": "AA_LTE", "desloc": True},
        {"key": "agua", "label": "Análise de laudo de qualidade de água", "pct": 0.15, "base": "LICENCA", "desloc": False},
        {"key": "solo", "label": "Análise de laudo de qualidade do solo", "pct": 0.15, "base": "LICENCA", "desloc": False},
        {"key": "ar", "label": "Análise de laudo de qualidade do ar", "pct": 0.15, "base": "LICENCA", "desloc": False},
        {"key": "isocinetica", "label": "Amostragem isocinética / teste de queima", "pct": 0.30, "base": "LICENCA", "desloc": True},
        {"key": "plano_amostragem", "label": "Avaliação do plano de amostragem / teste de queima", "pct": 0.15, "base": "LICENCA", "desloc": False},
        {"key": "calibracao", "label": "Avaliação de certificado de calibração / incerteza de medição", "pct": 0.15, "base": "LICENCA", "desloc": False},
        {"key": "aterro_ete", "label": "Monitoramento de aterros sanitários e ETEs", "pct": 0.40, "base": "LICENCA", "desloc": False},
        {"key": "mistura_residuos", "label": "Automonitoramento de mistura, armazenamento e transporte de resíduos", "pct": 0.30, "base": "LICENCA", "desloc": True},
        {"key": "triagem", "label": "Acompanhamento de triagem/compostagem de resíduos orgânicos", "pct": 0.10, "base": "LICENCA", "desloc": True},
        {"key": "prada_area", "label": "Plano de recuperação de áreas degradadas", "pct": 0.30, "base": "LICENCA", "desloc": True},
        {"key": "emergencia", "label": "Plano de ação/atendimento a emergência", "pct": 0.15, "base": "LICENCA", "desloc": True},
        {"key": "vistoria_viabilidade", "label": "Vistoria de viabilidade ambiental", "pct": 0.30, "base": "LP", "desloc": True},
        {"key": "fauna_monitoramento", "label": "Manejo de fauna silvestre: acompanhamento do plano de monitoramento", "pct": 0.10, "base": "AA_LTE", "desloc": True},
        {"key": "fauna_resgate", "label": "Manejo de fauna silvestre: salvamento, resgate e destinação", "pct": 0.10, "base": "AA_LTE", "desloc": True},
        {"key": "fauna_sinantropica", "label": "Autorização de manejo de fauna sinantrópica", "pct": 0.10, "base": "AA_LTE", "desloc": True},
        {"key": "outros", "label": "Serviço de controle ambiental não previsto anteriormente", "pct": 0.15, "base": "LICENCA", "desloc": True},
        {"key": "passivo", "label": "Acompanhamento de recuperação de passivo ambiental (NT × THT × 1,5)", "formula": "passivo", "desloc": True},
    ],
    "laboratorio": {
        "Análise sensorial": [["Aspecto", 0.20], ["Odor", 0.20], ["Sabor", 0.20]],
        "Físico-químicos": [["Condutividade", 0.46], ["Cor", 0.54], ["pH", 0.34], ["Salinidade", 0.50], ["Temperatura", 0.20], ["Turbidez", 0.27]],
        "Matéria orgânica": [["DBO", 1.50], ["DQO", 1.97], ["COT", 2.00]],
        "Série de sólidos": [["Sólidos Decantáveis", 0.36], ["Sólidos Dissolvidos Fixos", 0.63], ["Sólidos Dissolvidos Totais", 0.63], ["Sólidos Dissolvidos Voláteis", 0.63], ["Sólidos Fixos", 0.83], ["Sólidos Suspensos Fixos", 0.83], ["Sólidos Suspensos Totais", 0.83], ["Sólidos Suspensos Voláteis", 0.73], ["Sólidos Totais", 0.83], ["Sólidos Voláteis", 0.73]],
        "Químicos": [["Acidez Carbônica", 0.47], ["Acidez Mineral", 0.47], ["Acidez Total", 0.47], ["Alcalinidade de Bicarbonatos", 0.72], ["Alcalinidade de Carbonatos", 0.72], ["Alcalinidade de Hidróxidos", 0.72], ["Alcalinidade Total", 0.72], ["Alumínio", 2.00], ["Amônia", 1.50], ["Arsênio", 3.00], ["Bário", 2.00], ["Cádmio Total", 2.00], ["Chumbo", 1.50], ["Cianeto", 3.00], ["Cloretos", 0.87], ["Cloro Residual Combinado", 1.00], ["Cloro Residual Livre", 1.00], ["Cloro Residual Total", 0.20], ["Clorofila a", 2.50], ["Cobre", 1.50], ["Cromo Hexavalente", 2.00], ["Cromo Total", 2.00], ["Dureza de Carbonatos", 0.49], ["Dureza de Não Carbonatos", 0.49], ["Dureza Total", 0.64], ["Fenóis", 3.50], ["Ferro Dissolvido", 0.75], ["Fluoreto", 2.50], ["Fosfatos", 1.50], ["Fósforo Total", 2.00], ["Magnésio", 2.00], ["Manganês", 1.50], ["Mercúrio", 4.00], ["Níquel", 1.50], ["Nitratos", 1.50], ["Nitritos", 1.50], ["Nitrogênio Total", 2.00], ["Óleos e Graxas", 3.00], ["Oxigênio Consumido", 1.00], ["Oxigênio Dissolvido", 1.20], ["Potássio", 2.00], ["Prata", 3.50], ["Selênio", 2.00], ["Sílica", 1.50], ["Sódio", 2.00], ["Sulfatos", 1.50], ["Zinco", 3.00]],
    },
}

DOC_LABELS = {
    "LP": "Licença Prévia (LP)",
    "LI": "Licença de Instalação (LI)",
    "LO": "Licença de Operação (LO)",
    "LOP": "Licença de Operação para Pesquisa (LOP)",
    "LAU": "Licença Ambiental Única (LAU)",
    "LAC": "Licença por Adesão e Compromisso (LAC)",
    "LAI_LAO": "Licença de Alteração de Instalação ou de Operação (LAI/LAO)",
    "AA_LTE": "Autorização Ambiental ou Licença de Transporte Estadual (AA/LTE)",
    "LVPE": "Licença Veicular de Propaganda e Eventos (LVPE)",
    "Registro": "Registro",
    "LP_LI": "Unificação: Licença Prévia + Instalação (LP+LI)",
    "LP_LI_LO": "Unificação: Licença Prévia + Instalação + Operação (LP+LI+LO, mais 10%)",
    "LOC": "Licença de Operação Corretiva (LOC: LP+LI+LO, mais 10%)",
}

# --------------------------------------------------------------------------
# Correções do catálogo
# --------------------------------------------------------------------------
# Códigos provisórios (idx) trocados pelo código impresso na ficha do Anexo J.
# O código com zero à esquerda entra como alternativo para a busca achar.
CODIGOS_IDX = {
    "idx92": ("48.33.77", "48.33.077"),
    "idx140": ("56.34.84", "56.34.084"),
    "idx171": ("64.8.499", "64.08.499"),
    "idx186": ("64.40.50", "64.40.050"),
    "idx262": ("72.08.83", "72.08.083"),
}

# Fórmulas por área (Anexo J, faixa Extraordinário marcada com (*)).
F_AC = {"LP": 0.15, "LI": 0.3, "LO": 0.2}      # Autorização e Concessão, >= 200 ha
F_RL = {"LP": 0.8, "LI": 1.5, "LO": 1}         # Regime de Licenciamento, >= 50 ha
F_LG = {"LO": 1}                               # Lavra Garimpeira, >= 50 ha
FORMULAS = {}
for c in ["64.24.200", "64.24.600", "64.24.800", "64.32.100", "64.32.200", "64.32.300",
          "64.32.500", "64.32.600", "64.32.700", "64.32.800", "64.32.900", "64.40.50",
          "64.40.100", "64.40.200", "64.40.250", "64.40.350", "64.40.450", "64.40.550",
          "64.40.650", "64.40.700", "64.40.800", "64.40.900", "64.48.333", "64.56.111",
          "64.56.333", "64.56.555", "64.56.777", "64.64.333", "64.64.666", "64.72.200",
          "64.72.400", "64.72.600", "64.80.200", "64.80.400", "64.80.600", "64.80.800"]:
    FORMULAS[c] = (200, F_AC)
for c in ["64.40.150", "64.40.600", "64.40.750", "64.40.850", "64.40.950", "64.56.222",
          "64.56.444", "64.56.666", "64.56.888", "64.72.800"]:
    FORMULAS[c] = (50, F_RL)
for c in ["64.24.400", "64.32.400", "64.40.300", "64.40.400", "64.40.500", "64.48.666"]:
    FORMULAS[c] = (50, F_LG)
FORMULAS["64.8.499"] = (5, {"LOP": 7})
FORMULAS["64.56.900"] = (5, {"LO": 3.3})
FORMULAS["64.88.666"] = (10, {"AA_LTE": 3.3})

# Atividades que não estavam no catálogo.
FALTANTES = [
    {
        "codigo": "64.64.333", "codigos_alt": [], "codigos_rotulados": [],
        "nome": "Lavra de sal gema - (Autorização e Concessão)",
        "grupo": "Lavra de Minérios", "subgrupo": None, "tipo_criterio": "especifico",
        "unidade": "Área da ANM (ha)",
        "faixas": [
            {"tier": "MICRO", "min": None, "max": 50, "faixa_dupla": None, "letra": "E", "tag": None},
            {"tier": "PEQUENO", "min": 50, "max": 100, "faixa_dupla": None, "letra": "G", "tag": None},
            {"tier": "MEDIO", "min": 100, "max": 150, "faixa_dupla": None, "letra": "H", "tag": None},
            {"tier": "GRANDE", "min": 150, "max": 200, "faixa_dupla": None, "letra": "I", "tag": None},
        ],
        "obs": "", "doc_hint": None,
    },
    {
        "codigo": "80.49.050", "codigos_alt": [], "codigos_rotulados": [],
        "nome": "Homologação e renovação anual de acesso ao SISPASS para Criação Amadora de Passeriformes Silvestres Nativos",
        "grupo": "Criação de Passeriformes Silvestres (SISPASS)", "subgrupo": "SERVIÇOS REALIZADOS NO SISPASS",
        "tipo_criterio": "fixo", "valor_fixo": 2, "unidade": "Número de aves",
        "faixas": [
            {"tier": "MICRO", "min": None, "max": 6, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "PEQUENO", "min": 6, "max": 20, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "MEDIO", "min": 20, "max": 40, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "GRANDE", "min": 40, "max": 60, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "EXTRAORDINARIO", "min": 60, "max": 100, "faixa_dupla": None, "letra": None, "tag": None},
        ],
        "obs": "Atividade sujeita a Autorização Ambiental (AA). Valor fixo de 2 UFRPB em todos os portes.",
        "doc_hint": "AA_LTE",
    },
    {
        "codigo": "88.33.504", "codigos_alt": [], "codigos_rotulados": [],
        "nome": "Área de Soltura de Animais Silvestres (ASAS)",
        "grupo": "Fauna", "subgrupo": "EMPREENDIMENTOS DE FAUNA",
        "tipo_criterio": "fixo", "valor_fixo": 0, "unidade": "Área do empreendimento (ha)",
        "faixas": [
            {"tier": "MICRO", "min": None, "max": 10, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "PEQUENO", "min": 10, "max": 20, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "MEDIO", "min": 20, "max": 30, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "GRANDE", "min": 30, "max": 40, "faixa_dupla": None, "letra": None, "tag": None},
            {"tier": "EXTRAORDINARIO", "min": 40, "max": None, "faixa_dupla": None, "letra": None, "tag": None},
        ],
        "obs": "Isento em todos os portes.", "doc_hint": None,
    },
]
for cod, nome in [("88.66.835", "Transporte interestadual de animais silvestres (por formulário, até 50 espécimes)"),
                  ("88.66.946", "Transporte intermunicipal de animais silvestres (por formulário, até 50 espécimes)")]:
    FALTANTES.append({
        "codigo": cod, "codigos_alt": [], "codigos_rotulados": [],
        "nome": nome, "grupo": "Fauna", "subgrupo": "MANEJO DE FAUNA SILVESTRE",
        "tipo_criterio": "fixo", "valor_fixo": 0, "unidade": None,
        "faixas": [
            {"tier": "MICRO", "min": None, "max": None, "faixa_dupla": None, "letra": None, "tag": None,
             "descricao": "Microempresa ou pessoa física"},
            {"tier": "PEQUENO", "min": None, "max": None, "faixa_dupla": None, "letra": None, "tag": None,
             "descricao": "Demais empresas"},
        ],
        "obs": "Atividade sujeita a Autorização Ambiental (AA). Isento. Porte pré-definido: micro para microempresa ou pessoa física, pequeno para as demais empresas.",
        "doc_hint": "AA_LTE",
    })

# Fichas que o extrator leu como "específicas", mas que usam os Critérios Base do Anexo A.
VIRA_GENERICO = {
    "48.22.090": "generico_II", "48.22.630": "generico_II", "48.22.710": "generico_II",
    "48.22.830": "generico_II", "48.44.572": "generico_II",
    "72.63.445": "generico_I", "72.63.815": "generico_I",
}

# Letras conferidas nas páginas 293 a 300 do PDF (subgrupo 72.63).
LETRAS = {
    "72.63.149": "KLNOP", "72.63.223": "KLNOP", "72.63.197": "GLNOP",
    "72.63.445": "JLNOP", "72.63.519": "JLNOP",
    "72.63.741": "BCEFG", "72.63.963": "BCEFG", "72.63.815": "BCEFG",
}

UNIDADES = {
    "16.30.599": "Número de animais",
    "48.55.250": "Nº de jazigos",
    "08.49.500": "Número de árvores (unidades)",
    "08.49.950": None,
    "24.66.333": "Comprimento de rede (km)",
    "32.15.286": "Nº de veículos",
    "32.45.715": "Tonelada/dia",
    "32.60.375": "Tonelada/dia",
    "32.75.250": "Capacidade instalada (t/h)",
    "40.70.499": "Potência gerada (MW)",
    "48.11.572": "Área do empreendimento (ha)",
    "48.55.375": "Área do empreendimento (ha) | Nº de jazigos",
    "48.88.333": None,
    "48.88.666": None,
    "80.49.750": None,
}
for c in ["48.22.890", "48.33.154", "56.17.318", "32.45.143", "32.45.429", "48.11.858",
          "48.22.540", "48.22.845", "48.44.858", "56.17.424"]:
    UNIDADES[c] = "Área do empreendimento (m²)"

DESCRICOES = {
    "48.88.333": {"MICRO": "Motos, motocicletas, bicicletas e similares", "PEQUENO": "Carros de passeio",
                  "MEDIO": "Carros utilitários", "GRANDE": "Mini-trio ou mini-trio recreativo"},
    "48.88.666": {"EXTRAORDINARIO": "Trio-elétrico ou trio-elétrico fantasia"},
}

# Nomes que a extração do PDF perdeu (conferidos na lista de atividades da NA-101).
NOMES = {
    "72.66.100": "Beneficiamento de fibras têxteis vegetais",
}

# Ajustes pontuais de faixa (min, max) por código e porte.
FAIXAS_AJUSTE = {
    ("48.11.715", "GRANDE"): {"min": 10},
    # 56.90.800: a norma escreve Grande "> 50 ≤ 100" e deixa um vão entre 10 e 50 ha.
    # O vão fica como está (a tela avisa e manda consultar a SUDEMA); não supomos que seja 10.
    ("56.90.800", "GRANDE"): {"min": 50},
    ("40.80.499", "MICRO"): {"max": 1},
}

# Criações abaixo do porte mínimo da ficha aparecem como dispensadas no Anexo C.
DISPENSA_ANEXO_C = {
    "16.15.599": ("25.182", "Avicultura industrial (postura e corte) até 210.000 animais"),
    "16.30.599": ("25.272", "Suinocultura (industrial) até 1000 animais"),
    "16.45.599": ("25.363", "Ovinocaprinocultura (intensivo) até 700 animais"),
    "16.60.699": ("25.454", "Bovinocultura e Bubalinocultura (intensivo) até 650 animais"),
    "16.75.200": ("25.545", "Carcinicultura com área inferior a 5 ha"),
    "16.75.400": ("25.636", "Piscicultura com área inferior a 5 ha"),
    "16.75.600": ("25.727", "Miticultura e/ou ostreicultura inferior a 500 sementes"),
    "16.75.800": ("25.817", "Ranicultura com área inferior a 400 m²"),
}


def normaliza_unidade(u):
    if u is None:
        return None
    u = re.sub(r"\s+", " ", u).strip()
    if not u:
        return None
    for quebrado, certo in [("empreendime nto", "empreendimento"), ("Empreendi mento", "Empreendimento"),
                            ("Empreendimen to", "Empreendimento"), ("Capacidad e", "Capacidade")]:
        u = u.replace(quebrado, certo)
    u = re.sub(r"\((HA|Ha|ha)\)", "(ha)", u)
    u = re.sub(r"\((M²|m²)\)", "(m²)", u)
    u = re.sub(r"\((KM|Km)\)", "(km)", u)
    u = u.replace("(M)", "(m)").replace("(M³/H)", "(m³/h)")
    trocas = {
        "TONELADA/DIA": "Tonelada/dia", "TONELADA/MÊS": "Tonelada/mês",
        "Nº DE VEÍCULOS": "Nº de veículos", "nº DE PASSAGEIROS": "Nº de passageiros",
        "(PASSAGEIROS X 1000/ANO)": "Passageiros por ano (× 1000)",
        "consumo em M³": "Consumo (m³)", "capacidade instalada (t/h)": "Capacidade instalada (t/h)",
        "Número de Aves": "Número de aves", "Área do Empreendimento (ha)": "Área do empreendimento (ha)",
        "Área do Empreendimento (m²)": "Área do empreendimento (m²)",
        "Comprimento de Rede (km)": "Comprimento de rede (km)", "Tensão(kV)": "Tensão (kV)",
        "Área do empreendimento/ Nº de jazigos": "Área do empreendimento (ha) | Nº de jazigos",
        "Capacidade de produção (L/H)": "Capacidade de produção (L/h)",
        "Área Explorada (ha)": "Área explorada (ha)", "Área Manejada (ha)": "Área manejada (ha)",
        "Superfície (ha) e Volume (10^6 m³)": "Superfície (ha) | Volume (milhões de m³)",
        "Nº de Habitantes e Ton/dia": "Nº de habitantes | Tonelada/dia",
    }
    u = trocas.get(u, u)
    u = u.replace("Área do Empreendimento", "Área do empreendimento")
    return u


def limpa_obs(o):
    if not o:
        return ""
    o = re.sub(r"\s+", " ", o).strip()
    o = re.split(r"\s*(?:SUBGRUPO|SUGRUPO|GRUPO\s*\d|CODIGO DA|\d+\s*-\s*LAVRA DE)", o)[0].strip()
    o = o.replace("permanentee ", "permanente e ")
    # número de página solto no fim (ex.: "... (AA). 380" ou só "374")
    o = re.sub(r"(?:^|(?<=[.;:)])|(?<=temporário))\s*\d{1,3}$", "", o).strip()
    o = re.sub(r"(?<=Registro)\s+\d{3}$", "", o)
    o = re.sub(r"(?<=licenciada)\s+\d{3}$", "", o)
    o = o.replace("excedente..", "excedente.").replace("Nota 02 ,", "Nota 02,")
    return o


def faixa(tier, letra=None, mn=None, mx=None, **extra):
    d = {"tier": tier, "min": mn, "max": mx, "faixa_dupla": None, "letra": letra, "tag": None}
    d.update(extra)
    return d


def corrigir(b):
    log = []
    b["meta"] = META
    b["ufrpb"] = UFRPB
    b["parametros"] = PARAMETROS
    b["docLabels"] = DOC_LABELS

    # Anexo B, letra R: o valor 125 é da AA/LTE, não da LAI/LAO.
    r = b["anexoB"]["R"]
    if r.get("LAI_LAO") == 125 and r.get("AA_LTE") is None:
        r["LAI_LAO"], r["AA_LTE"] = None, 125
        log.append("Anexo B R: 125 movido de LAI/LAO para AA/LTE")

    cat = b["catalogo"]

    # Códigos provisórios
    for a in cat:
        if a["codigo"] in CODIGOS_IDX:
            novo, alt = CODIGOS_IDX[a["codigo"]]
            log.append(f"{a['codigo']} -> {novo}")
            a["codigo"] = novo
            if alt not in a["codigos_alt"]:
                a["codigos_alt"].append(alt)

    # Avicultura: código da ficha 16.15.599; 49.65.360 é o código da LAU.
    for a in cat:
        if a["codigo"] == "49.65.360" and a["nome"].startswith("Avicultura industrial"):
            a["codigo"] = "16.15.599"
            a["codigos_alt"] = ["49.65.360"]
            a["codigos_rotulados"] = [{"tipo": "LAU", "codigo": "49.65.360"}]
            log.append("Avicultura industrial: código 16.15.599, LAU 49.65.360")

    # Atividades faltantes
    existentes = {a["codigo"] for a in cat}
    for nova in FALTANTES:
        if nova["codigo"] not in existentes:
            cat.append(json.loads(json.dumps(nova)))
            log.append(f"incluída {nova['codigo']}")

    por_cod = {a["codigo"]: a for a in cat}

    # Específicas que são genéricas
    for cod, tipo in VIRA_GENERICO.items():
        a = por_cod[cod]
        a["tipo_criterio"] = tipo
        a["unidade"] = None
        for f in a["faixas"]:
            f["min"] = f["max"] = None
            f["faixa_dupla"] = None

    # Letras das genéricas do subgrupo 72.63
    for cod, letras in LETRAS.items():
        a = por_cod[cod]
        a["faixas"] = [faixa(t, l) for t, l in zip(TIERS, letras)]

    # Unidades
    for a in cat:
        a["unidade"] = normaliza_unidade(a.get("unidade"))
        if a["tipo_criterio"].startswith("generico"):
            a["unidade"] = None
    for cod, u in UNIDADES.items():
        por_cod[cod]["unidade"] = u

    # Descrições de porte para atividades sem régua numérica
    for cod, desc in DESCRICOES.items():
        for f in por_cod[cod]["faixas"]:
            if f["tier"] in desc:
                f["descricao"] = desc[f["tier"]]

    # Nomes perdidos na extração
    for cod, nome in NOMES.items():
        if not por_cod[cod]["nome"].strip():
            por_cod[cod]["nome"] = nome
            log.append(f"{cod}: nome restaurado")

    # 48.55.375 tem dois critérios: confere a faixa dupla
    for f in por_cod["48.55.375"]["faixas"]:
        if not f.get("faixa_dupla"):
            raise SystemExit("48.55.375 sem faixa_dupla")

    # Ajustes de faixa
    for (cod, tier), mud in FAIXAS_AJUSTE.items():
        for f in por_cod[cod]["faixas"]:
            if f["tier"] == tier:
                f.update(mud)
    # SISPASS: Extraordinário começa em >50, não em 51
    for a in cat:
        if a["codigo"].startswith("80.49."):
            for f in a["faixas"]:
                if f["tier"] == "EXTRAORDINARIO" and f["min"] == 51:
                    f["min"] = 50

    # 32.60.125: dois critérios (habitantes e t/dia), lidos da ficha
    hab = [(None, 3000), (3000, 5000), (5000, 10000), (10000, 15000), (15000, None)]
    td = [(None, 3), (3, 5), (5, 10), (10, 15), (15, None)]
    for f, h, t in zip(por_cod["32.60.125"]["faixas"], hab, td):
        f["min"], f["max"] = h
        f["faixa_dupla"] = [list(h), list(t)]
    por_cod["32.60.125"]["unidade"] = "Nº de habitantes | Tonelada/dia"

    # Atividades florestais: acréscimo em reais por unidade acima do Extraordinário
    for cod, reais in [("08.49.100", 0.10), ("08.49.200", 0.10), ("08.49.400", 0.10),
                       ("08.49.300", 0.10), ("08.49.600", 0.10), ("08.49.900", 0.010)]:
        for f in por_cod[cod]["faixas"]:
            if f["tier"] == "EXTRAORDINARIO":
                f["excedente_reais"] = {"por_unidade": reais, "acima_de": f["min"]}

    # 32.60.375: EIA/RIMA em Médio, Grande e Extraordinário (ficha do Anexo J)
    for f in por_cod["32.60.375"]["faixas"]:
        if f["tier"] in ("MEDIO", "GRANDE", "EXTRAORDINARIO"):
            f["tag"] = "EIA/RIMA"

    # Fórmulas de mineração
    for cod, (limite, coef) in FORMULAS.items():
        a = por_cod[cod]
        a["intervalo"] = "fechado_a_esquerda"   # a ficha usa "<": 50 <100 quer dizer 50 <= x < 100
        a["faixas"] = [f for f in a["faixas"] if f["tier"] != "EXTRAORDINARIO"]
        a["faixas"].append(faixa("EXTRAORDINARIO", None, limite, None, tag="*", formula=coef))
        if a["unidade"] is None:
            a["unidade"] = "Área (ha)"
    for cod in ["64.88.666"]:
        por_cod[cod]["unidade"] = "Área de requerimento (ha)"
    for cod in ["64.8.499", "64.56.900"]:
        por_cod[cod]["unidade"] = "Área de requerimento (ha)"

    # Licença indicada pela ficha (LAU ou LAC em uma faixa)
    for a in cat:
        for f in a["faixas"]:
            if f.get("tag") in ("LAU", "LAC"):
                f["licenca_indicada"] = f["tag"]

    # doc_hint: o Anexo B chama a coluna de AA_LTE
    for a in cat:
        if a.get("doc_hint") == "AA":
            a["doc_hint"] = "AA_LTE"

    # Dispensa do Anexo C abaixo do porte mínimo
    for cod, (cod_c, texto) in DISPENSA_ANEXO_C.items():
        por_cod[cod]["dispensa_abaixo"] = {"anexo_c": cod_c, "texto": texto}

    # Observações
    for a in cat:
        a["obs"] = limpa_obs(a.get("obs"))

    # Porte único (uma faixa só, sem régua)
    for a in cat:
        if a["tipo_criterio"] == "especifico" and len(a["faixas"]) == 1 and a["faixas"][0]["min"] is None and a["faixas"][0]["max"] is None:
            a["unidade"] = None

    # Avisos jurídicos
    for a in cat:
        a.pop("aviso_juridico", None)
        if a["grupo"] in AVISO_JURIDICO_GRUPO:
            a["aviso_juridico"] = AVISO_JURIDICO_GRUPO[a["grupo"]]

    cat.sort(key=lambda a: (a["grupo"], a["nome"]))
    return log


def main():
    b = json.loads(ARQ.read_text(encoding="utf-8"))
    log = corrigir(b)
    ARQ.write_text(json.dumps(b, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ARQ_LEGIVEL.write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for linha in log:
        print(" -", linha)
    print(f"bundle gravado: {len(b['catalogo'])} atividades")


if __name__ == "__main__":
    main()
