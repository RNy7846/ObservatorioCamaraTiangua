"""Constantes do pipeline. Tudo que é configurável e auditável fica aqui."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("OBS_DATA_DIR", ROOT / "web" / "public" / "data"))
CACHE_DIR = Path(os.environ.get("OBS_CACHE_DIR", ROOT / "etl" / "cache"))

BASE_URL = "https://camaratiangua.ce.gov.br"
TCE_API = "https://api.tce.ce.gov.br/index.php/sim/1_0"
TCE_CODIGO_MUNICIPIO = "169"  # Tianguá no SIM/TCE-CE
TCE_CODIGO_ORGAO_CAMARA = "01"

USER_AGENT = (
    "ObservatorioLegislativoTiangua/1.0 "
    "(+https://github.com/; robo civico de dados abertos; respeita rate-limit)"
)

# Intervalo mínimo entre requisições ao mesmo host. O portal devolve 429 se
# pressionado; 2,5 s mostrou-se estável na descoberta.
MIN_INTERVAL_S = float(os.environ.get("OBS_MIN_INTERVAL", "2.5"))
TIMEOUT_S = float(os.environ.get("OBS_TIMEOUT", "90"))
MAX_RETRIES = int(os.environ.get("OBS_MAX_RETRIES", "5"))
# API do TCE-CE (coleta das 184 Câmaras): intervalo mínimo entre inícios de requisição. Nunca abaixo de 1 s.
MIN_INTERVAL_TCE_S = float(os.environ.get("OBS_MIN_INTERVAL_TCE", "1.0"))

# Janela de coleta
MESES_HISTORICO = 24
# Sessões: re-checar sessões recentes (atas costumam ser publicadas depois)
SESSOES_RECHECK_DIAS = 60
# PDFs de ata são grandes (~11 MB). Limita downloads novos por execução.
MAX_NOVAS_ATAS_POR_EXECUCAO = int(os.environ.get("OBS_MAX_ATAS", "10"))
# Listagens HTML paginadas (para mapear IDs internos): teto por execução.
MAX_PAGINAS_LISTAGEM = int(os.environ.get("OBS_MAX_PAGES", "200"))

LEGISLATURA_ATUAL = "3"  # 3ª Legislatura (2025-2028)
MANDATO_INICIO = "2025-01-01"

# População residente — IBGE, API servicodados (consultada em 09/12/2026)
# Censo 2022 (agregado 4709) e estimativas (agregado 6579), município 2313401.
POPULACAO_IBGE = {
    2022: 81506,  # Censo Demográfico 2022
    2024: 86137,  # estimativa
    2025: 86968,  # estimativa
    2026: 87757,  # estimativa
}
POPULACAO_FONTE = (
    "IBGE — Censo 2022 (tabela 4709) e Estimativas da População (tabela 6579), "
    "município de Tianguá-CE (2313401)"
)


def populacao_para_ano(ano: int) -> tuple[int, int]:
    """Retorna (população, ano_de_referência) mais próxima disponível."""
    if ano in POPULACAO_IBGE:
        return POPULACAO_IBGE[ano], ano
    anos = sorted(POPULACAO_IBGE)
    anteriores = [a for a in anos if a <= ano]
    ref = anteriores[-1] if anteriores else anos[0]
    return POPULACAO_IBGE[ref], ref


# URLs oficiais
URLS = {
    "despesas_export": BASE_URL
    + "/transparencia/transparencia/imap-despesa/export/?tab={tab}&export_parts=1&format=csv",
    "despesas_portal": BASE_URL + "/transparencia/transparencia-administrativa/",
    "contratos_lista": BASE_URL + "/transparencia/transparencia-administrativa/contratos/",
    "contratos_export": BASE_URL
    + "/transparencia/transparencia-administrativa/contratos/export/?export_parts=1&format=json",
    "contrato_detalhe": BASE_URL + "/transparencia/transparencia-administrativa/contratos/{id}/resumo/",
    "leis_lista": BASE_URL + "/institucional/legislacao/",
    "leis_export": BASE_URL + "/institucional/legislacao/export/?export_parts=1&format=json&ano={ano}",
    "lei_detalhe": BASE_URL + "/atividade-legislativa/materias-legislativas/norma-juridica/{id}/detalhe/",
    "parlamentares": BASE_URL + "/parlamentares/",
    "perfil": BASE_URL + "/parlamentares/{id}/perfil/",
    "materias_parlamentar": BASE_URL + "/parlamentares/{id}/materias/",
    "mesa": BASE_URL + "/parlamentares/mesa-diretora/",
    "proposicoes_lista": BASE_URL + "/atividade-legislativa/proposicoes/proposicoes/",
    "proposicoes_export": BASE_URL
    + "/atividade-legislativa/proposicoes/proposicoes/export/?legislatura={leg}&export_parts=1&format=json",
    "materia_detalhe": BASE_URL
    + "/atividade-legislativa/materias-legislativas/materia-legislativa/{id}/detalhe/",
    "diarias_lista": BASE_URL + "/transparencia/transparencia-administrativa/diarias/",
    "diarias_export": BASE_URL
    + "/transparencia/transparencia-administrativa/diarias/export/?export_parts=1&format=json",
    "sessoes_lista": BASE_URL + "/atividade-legislativa/sessoes/",
    "sessoes_export": BASE_URL + "/atividade-legislativa/sessoes/export/?export_parts=1&format=json",
    "sessao_resumo": BASE_URL + "/atividade-legislativa/sessoes/{id}/resumo/",
    "sessao_presenca": BASE_URL + "/atividade-legislativa/sessoes/{id}/parlamentares/presenca/",
    "sessao_resultados": BASE_URL + "/atividade-legislativa/sessoes/{id}/resultados/",
    "sessao_ata": BASE_URL + "/atividade-legislativa/sessoes/{id}/ata/",
    "sessao_pauta": BASE_URL + "/atividade-legislativa/sessoes/{id}/proposicoes/",
}
