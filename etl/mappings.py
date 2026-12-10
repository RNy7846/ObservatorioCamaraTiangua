"""Dicionários auditáveis de classificação.

Tudo aqui é regra explícita e revisável — nenhum modelo estatístico. Qualquer
cidadão pode ler este arquivo e entender por que uma despesa ou lei recebeu
determinada categoria. Mudanças devem ser versionadas e justificadas no commit.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# 1. Macrocategorias de despesa
# ---------------------------------------------------------------------------
MACROCATEGORIAS = [
    "Pessoal/Folha",
    "Consultoria e Serviços",
    "Manutenção e Obras",
    "Diárias e Viagens",
    "Tecnologia e Comunicação",
    "Materiais/Insumos",
    "Outros",
]

# Elemento de despesa (Portaria STN/SOF 163/2001) → macrocategoria padrão.
# Chave: prefixo "G.M.EE" do código "3.3.90.14.00" (categoria.grupo.modalidade.elemento).
ELEMENTO_PARA_CATEGORIA: dict[str, str] = {
    "3.1.90.04": "Pessoal/Folha",  # contratação por tempo determinado
    "3.1.90.11": "Pessoal/Folha",  # vencimentos e vantagens fixas
    "3.1.90.13": "Pessoal/Folha",  # obrigações patronais
    "3.1.90.16": "Pessoal/Folha",  # outras despesas variáveis - pessoal civil
    "3.1.91.13": "Pessoal/Folha",
    "3.3.90.46": "Pessoal/Folha",  # auxílio-alimentação
    "3.3.90.49": "Pessoal/Folha",  # auxílio-transporte
    "3.3.90.08": "Pessoal/Folha",  # outros benefícios assistenciais do servidor
    "3.3.90.34": "Pessoal/Folha",  # outras despesas de pessoal - contratos de terceirização (LRF art. 18 §1º)
    "3.3.90.14": "Diárias e Viagens",  # diárias - civil
    "3.3.90.37": "Consultoria e Serviços",  # locação de mão de obra
    "4.4.90.40": "Tecnologia e Comunicação",  # serviços de TIC - PJ (investimento)
    "3.3.90.33": "Diárias e Viagens",  # passagens e locomoção
    "3.3.90.35": "Consultoria e Serviços",  # serviços de consultoria
    "3.3.90.36": "Consultoria e Serviços",  # outros serviços de terceiros - PF
    "3.3.90.39": "Consultoria e Serviços",  # outros serviços de terceiros - PJ (refinado por palavra-chave)
    "3.3.90.40": "Tecnologia e Comunicação",  # serviços de TIC - PJ
    "3.3.90.30": "Materiais/Insumos",  # material de consumo
    "3.3.90.32": "Materiais/Insumos",  # material de distribuição gratuita
    "4.4.90.52": "Materiais/Insumos",  # equipamentos e material permanente (refinado)
    "4.4.90.51": "Manutenção e Obras",  # obras e instalações
    "3.3.90.91": "Outros",  # sentenças judiciais
    "3.1.90.91": "Outros",
    "3.3.90.92": "Outros",  # despesas de exercícios anteriores
    "3.1.90.92": "Outros",
    "3.3.90.47": "Outros",  # obrigações tributárias e contributivas
    "3.3.90.93": "Outros",  # indenizações e restituições
}

# Quando a Câmara publica o elemento sem código (ex.: "Diárias - civil").
DESCRICAO_ELEMENTO_PARA_CATEGORIA: dict[str, str] = {
    "DIARIAS - CIVIL": "Diárias e Viagens",
    "SERV. TECNOLOGIA INFORMACAO/COMUNIC.- PJ": "Tecnologia e Comunicação",
    "MATERIAL DE CONSUMO": "Materiais/Insumos",
    "OUTROS SERV. DE TERC. PESSOA JURIDICA": "Consultoria e Serviços",
    "VENCIMENTOS E VANT. FIXAS PESSOAL CIVIL": "Pessoal/Folha",
    "OBRIGACOES PATRONAIS": "Pessoal/Folha",
}

# Refinamentos por palavra-chave no objeto (aplicados só aos elementos listados,
# na ordem; primeira regra que casar vence). Termos sem acento, caixa alta.
REGRAS_PALAVRA_CHAVE: list[tuple[tuple[str, ...], tuple[str, ...], str]] = [
    # (elementos onde vale, termos, categoria)
    (("3.3.90.39", "4.4.90.52", "3.3.90.30"),
     ("REFORMA", "OBRA", "CONSTRUCAO", "MANUTENCAO PREDIAL", "MANUTENCAO PREVENTIVA E CORRETIVA",
      "AR CONDICIONADO", "AR-CONDICIONADO", "PINTURA", "ELETRICA PREDIAL", "HIDRAULIC"),
     "Manutenção e Obras"),
    (("3.3.90.39", "4.4.90.52"),
     ("INTERNET", "SOFTWARE", "SISTEMA INFORMATIZADO", "PUBLICIDADE", "PUBLICITARI", "TRANSMISSAO",
      "VEICULACAO", "DIVULGACAO", "SITE", "PORTAL", "INFORMATICA", "TELEFONIA", "AUDIOVISUA",
      "IMPRESSAO", "EDITORIAL", "DIAGRAMACAO"),
     "Tecnologia e Comunicação"),
    (("3.3.90.39",),
     ("PASSAGE", "HOSPEDAGEM", "TRANSLADO"),
     "Diárias e Viagens"),
]


def _strip(s: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).upper()


def categorizar_despesa(natureza: str, objeto: str) -> tuple[str, str]:
    """Retorna (macrocategoria, regra_aplicada) — a regra fica no JSON para auditoria."""
    nat = (natureza or "").strip()
    code = nat.split(" - ")[0].strip()
    prefix = ".".join(code.split(".")[:4]) if code[:1].isdigit() else ""
    obj = _strip(objeto or "")
    for elementos, termos, categoria in REGRAS_PALAVRA_CHAVE:
        if prefix in elementos:
            for t in termos:
                if t in obj:
                    return categoria, f"palavra-chave '{t}' em {prefix}"
    if prefix in ELEMENTO_PARA_CATEGORIA:
        return ELEMENTO_PARA_CATEGORIA[prefix], f"elemento {prefix}"
    desc = _strip(nat.split(" - ", 1)[-1] if prefix else nat).strip()
    if desc in DESCRICAO_ELEMENTO_PARA_CATEGORIA:
        return DESCRICAO_ELEMENTO_PARA_CATEGORIA[desc], f"descrição '{desc}'"
    if prefix.startswith("3.1."):
        return "Pessoal/Folha", f"grupo pessoal {prefix}"
    return "Outros", "sem regra específica"


# ---------------------------------------------------------------------------
# 2. Classificação de leis e proposições: simbólica × substantiva
# ---------------------------------------------------------------------------
# "Tipo de classificação" publicado pela própria Câmara (proposições) que já
# define natureza simbólica, sem depender de palavra-chave.
CLASSIFICACOES_SIMBOLICAS = {
    "MOCAO DE PESAR", "MOCAO DE APLAUSO", "MOCAO DE CONGRATULACAO", "MOCAO",
    "TITULO DE CIDADAO", "MEDALHA DE HONRA AO MERITO",
    "DENOMINACAO DE LOGRADOUROS PUBLICOS", "DENOMINACAO DE PROPRIOS PUBLICOS",
}

# Padrões de ementa (sem acento, caixa alta) que indicam ato simbólico.
PADROES_SIMBOLICOS: list[tuple[str, str]] = [
    # o ato de nomear: "DENOMINA ...", "FICA DENOMINADA ...", "DÁ DENOMINAÇÃO ...".
    # NÃO casa citação de nome existente ("RODOVIA CINTURÃO VERDE, DENOMINADA RODOVIA ...").
    (r"^\W*(FICA\s+)?DENOMINAD?[AO]?\b", "denominação de logradouro/prédio"),
    (r"\b(FICA|FICAM|SERA|PASSA A SER|PASSA A SE) DENOMINAD", "denominação de logradouro/prédio"),
    (r"\b(DA|DISPOE SOBRE A|ALTERA A) DENOMINACAO\b", "denominação de logradouro/prédio"),
    (r"\b(TITULO|TITULOS) DE CIDADA", "título honorífico"),
    (r"\bTITULO (HONORIFICO|TIANGUAENSE|DE HONRA|DE TIANGUAENSE)\b", "título honorífico"),
    (r"\bCONCEDE\b.{0,25}\bTITULOS?\b", "título honorífico"),
    (r"\bCIDADAO(A)? (HONORARIO|TIANGUAENSE)", "título honorífico"),
    (r"\bMEDALHA\b", "comenda/medalha"),
    (r"\bCOMENDA\b", "comenda/medalha"),
    (r"\bDIPLOMA DE HONRA\b", "comenda/medalha"),
    (r"\bMOCAO\b", "moção"),
    (r"\bVOTOS? DE (PESAR|APLAUSO|CONGRATULA|LOUVOR)", "moção"),
    (r"\bINSTITUI (O )?(DIA|SEMANA|MES)\b", "data comemorativa"),
    (r"\b(DIA|SEMANA|MES) MUNICIPAL (D[AOE]S?)\b", "data comemorativa"),
    (r"\bCALENDARIO (OFICIAL )?DE EVENTOS\b", "data comemorativa"),
    (r"\bUTILIDADE PUBLICA\b", "declaração de utilidade pública"),
    (r"\bHOMENAGE", "homenagem"),
    (r"\bPATRIMONIO (CULTURAL )?IMATERIAL\b", "reconhecimento cultural"),
]

# Exceções: se a ementa trata de alteração de denominação de cargo, órgão ou
# secretaria, é administrativa (substantiva), não homenagem.
EXCECOES_SUBSTANTIVAS = [
    r"DENOMINACAO D[OA]S? (CARGO|ORGAO|SECRETARIA|FUNCAO|UNIDADE)",
    r"ALTERA A DENOMINACAO D[EOA]S? (CARGO|ORGAO|SECRETARIA)",
]

# Para datas comemorativas: se a ementa também cria programa/política pública,
# o conteúdo substantivo prevalece (ex.: "institui o programa X e a semana Y").
SUBSTANTIVO_PREVALECE_SOBRE_DATA = [r"PROGRAMA", r"POLITICA (MUNICIPAL|PUBLICA)", r"CRIA (O|A|OS|AS)"]

# Temas (tags automáticas). Ordem importa apenas para desempate no "tema principal".
TEMAS: dict[str, list[str]] = {
    "Saúde": ["QUIMIOTERAPIA", "DIABET", "PACIENTE", "AMPUTA", "HEMODIAL", "SAUDE", "HOSPITAL", "UBS", "MEDIC", "VACIN", "SUS", "ENFERM", "ODONTO", "PRE-NATAL",
              "PRE NATAL", "AMAMENTA", "AGENTES COMUNITARIOS", "AUTIS", "DOENCA", "CANCER", "FARMAC",
              "SAMU", "AMBULANCIA", "PSICOLOG", "MENTAL", "DENGUE"],
    "Educação": ["EDUCACIONA", "CAPACITA", "CURRICUL", "EDUCACAO", "ESCOLA", "ENSINO", "PROFESSOR", "CRECHE", "ALUNO", "ESTUDANT", "MAGISTERIO",
                 "BIBLIOTECA", "E.E.I.F", "EEIF", "LETRAMENTO", "TEMPO INTEGRAL"],
    "Inclusão e Assistência": ["JUVENTUDE", "JOVEM", "SEGURANCA ALIMENTAR", "MAES ATIPICAS", "ATIPIC", "DEFICIENCIA", "PCD", "ACESSIBILIDADE", "INCLUSAO", "IDOSO", "MULHER",
                               "VIOLENCIA", "CRIANCA", "ADOLESCENTE", "ASSISTENCIA SOCIAL", "VULNERAB",
                               "TEA", "NEURODIVERG", "LIBRAS", "RACIAL", "CONVIVENCIA", "CRAS", "CREAS",
                               "FOME", "POBREZA", "HABITACAO", "MORADIA"],
    "Infraestrutura e Mobilidade": ["ZELADORIA", "SISTEMA VIARIO", "TAXISTA", "MOTOTAXI", "TRANSPORTE", "PAVIMENTA", "CALCAMENTO", "ASFALT", "ESTRADA", "RUA", "AVENIDA", "PONTE",
                                    "ILUMINACAO", "SANEAMENTO", "AGUA", "ESGOTO", "DRENAGEM", "OBRA",
                                    "TRANSITO", "MOBILIDADE", "ESTACIONAMENTO", "PRACA", "PEDRA TOSCA",
                                    "RECAPEAMENTO", "LOMBADA", "SINALIZACAO", "POCO", "CISTERNA",
                                    "PASSAGEM MOLHADA", "LIMPEZA", "COLETA", "RESIDUOS", "TERRAPLAN",
                                    "MERCADO PUBLICO", "ABASTECIMENTO"],
    "Orçamento e Tributos": ["ORCAMENT", "CREDITO ADICIONAL", "CREDITO SUPLEMENTAR", "CREDITO ESPECIAL",
                             "TRIBUT", "IMPOSTO", "IPTU", "ISS", "TAXA", "LDO", "LOA", "PPA",
                             "DIRETRIZES ORCAMENTARIAS", "RECEITA", "DESPESA", "CONTAS DE GOVERNO",
                             "FISCAL", "REFIS", "DIVIDA"],
    "Administração Pública": ["SESSOES ORDINARIAS", "SESSAO ORDINARIA", "RESOLUCAO", "ASSESSORES", "LICENCA AO VEREADOR", "ACESSO A INFORMACAO", "LGPD", "DADOS PESSOAIS", "ARQUIVO", "IMOVEL", "DESAFETA", "CONSELHO MUNICIPAL", "DIARIAS", "PROCESSO LEGISLATIVO", "CARGO", "SERVIDOR", "VENCIMENTO", "GRATIFICACAO", "ESTRUTURA ADMINISTRATIVA",
                              "SECRETARIA", "REGIMENTO", "LEI ORGANICA", "CONCURSO", "PREVIDENC",
                              "ALIENACAO", "CONCESSAO DE SERVICO", "CONVENIO", "CONSORCIO", "AUTARQUIA",
                              "TRANSPARENCIA", "SUBSIDIO", "PROCURADOR"],
    "Meio Ambiente": ["MEIO AMBIENTE", "AMBIENTAL", "ARBORIZA", "ARVORE", "RECICL", "COLETA SELETIVA",
                      "PROTECAO ANIMAL", "ANIMAIS", "CAES", "GATOS", "NASCENTE", "SUSTENTAV"],
    "Desenvolvimento e Agricultura": ["AGRICUL", "PRODUTOR", "RURAL", "TURISMO", "EMPREGO", "RENDA",
                                      "EMPREENDED", "COMERCIO", "FEIRA", "COOPERATIV", "ECONOMIA"],
    "Cultura, Esporte e Lazer": ["CULTURA", "CULTURAL", "ESPORT", "LAZER", "FESTIVAL", "QUADRA",
                                 "CAMPO DE FUTEBOL", "ARTE", "MUSICA", "QUADRILHA", "EVENTO"],
    "Segurança Pública": ["RESGATE", "DEFESA CIVIL", "SEGURANCA PUBLICA", "GUARDA MUNICIPAL", "VIDEOMONITORAMENTO", "POLICIA",
                          "CRIMINALIDADE", "VIGILANCIA"],
}
TEMA_HOMENAGENS = "Homenagens e Títulos"

# Tipos de proposição normalizados (siglas usadas na UI)
TIPO_PROPOSICAO_SIGLA = {
    "PROJETO DE LEI ORDINARIA": "PLO",
    "PROJETO DE LEI COMPLEMENTAR": "PLC",
    "PROJETO DE DECRETO LEGISLATIVO": "PDL",
    "PROJETO DE RESOLUCAO": "PRE",
    "REQUERIMENTO LEGISLATIVO": "REQ",
    "REQUERIMENTO": "REQ",
    "INDICACAO": "IND",
    "PROJETO DE INDICACAO": "IND",
    "MOCAO": "MOC",
    "EMENDA A LEI ORGANICA DO MUNICIPIO": "ELOM",
    "EMENDA AO PROJETO DE LEI": "EMD",
    "EMENDA": "EMD",
    "SUB-EMENDA": "EMD",
    "SUBSTITUTIVO": "SUB",
    "MENSAGEM ADITIVA": "MSG",
    "VETO": "VETO",
    "PARECER": "PAR",
    "RECURSO": "REC",
}

# Agrupamento usado nos recortes do perfil (spec: PLO, PDL, Requerimento, Indicacao, Mocao)
GRUPO_TIPO = {
    "PLO": "PLO", "PLC": "PLO", "PDL": "PDL", "REQ": "Requerimento",
    "IND": "Indicacao", "MOC": "Mocao",
}

# Normas jurídicas (Coletânea de Leis): código do <select name="tipo">
TIPO_NORMA = {
    "1": "Lei", "2": "Lei Complementar", "3": "Decreto Legislativo", "4": "Decreto", "5": "Lei Orgânica",
    "6": "Resolução", "7": "Regimento Interno", "8": "Medida Provisória", "9": "Decreto Lei",
    "10": "Lei Delegada", "11": "Emenda Constitucional", "12": "Constituição Estadual",
    "13": "Constituição Federal", "14": "Emenda à Lei Orgânica", "16": "Emenda Constitucional de Revisão",
    "17": "Instrução Normativa", "18": "Legislação COVID-19", "19": "Portaria",
}
# Tipos de norma considerados "leis aprovadas pela Câmara" para os KPIs
TIPOS_NORMA_LEGISLATIVA = {"1", "2", "3", "6", "14"}
