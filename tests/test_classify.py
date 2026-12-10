"""Classificador simbólica × substantiva usando ementas REAIS da Câmara de Tianguá."""
import pytest

from etl.classify import classificar, temas_da_ementa
from etl.sources.legislative import parse_laws, parse_propositions


@pytest.mark.parametrize(
    "ementa",
    [
        "FICA DENOMINADA A RUA MAURO SÉRGIO TEIXEIRA DA SILVA,NO BAIRRO VEREADOR JOÃO ALBUQUERQUE E DÁ OUTRAS PROVIDÊNCIA",
        "DENOMINA DEROSA MARIA DOS SANTOS O SERVIÇO DE CONVIVÊNCIA E FORTALECIMENTO DE VÍNCULOS",
        "CONCEDE O TÍTULO TIANGUAENSE, A SRA. TAINAH MARINHO ALDIGUERI E DA OUTRAS PROVIDÊNCIAS.",
        "CONCEDE TÍTULO DE CIDADÃO HONORÁRIO TIANGUAENSE",
        'DENOMINA "RUA PADRE ANTÔNIO CLÁUDIO DE OLIVEIRA" A VIA PÚBLICA LOCALIZADA NO LOTEAMENTO DIVINA MISERICÓRDIA',
    ],
)
def test_simbolicas_reais(ementa):
    r = classificar(ementa, "Lei")
    assert r["tipo_impacto"] == "simbolica"
    assert r["tema_principal"] == "Homenagens e Títulos"


@pytest.mark.parametrize(
    "ementa,tema",
    [
        ("AUTORIZA O PODER EXECUTIVO A ABRIR CRÉDITO ADICIONAL ESPECIAL NO ORÇAMENTO MUNICIPAL", "Orçamento e Tributos"),
        ("DISPÕE SOBRE A DIVULGAÇÃO DO CRONOGRAMA DE OBRAS E SERVIÇOS DE PAVIMENTAÇÃO, RECAPEAMENTO",
         "Infraestrutura e Mobilidade"),
        ("INSTITUI DIRETRIZES PARA A OFERTA CONTÍNUA DE ORIENTAÇÕES SOBRE CUIDADOS COM RECÉM-NASCIDOS, AMAMENTAÇÃO "
         "E MANOBRAS DE DESENGASGO DURANTE O ACOMPANHAMENTO PRÉ-NATAL NA REDE PÚBLICA MUNICIPAL DE SAÚDE", "Saúde"),
        ("DISPÕE SOBRE A CRIAÇÃO DE CARGOS PÚBLICOS TEMPORÁRIOS NO ÂMBITO DA SECRETARIA MUNICIPAL DE EDUCAÇÃO",
         "Administração Pública"),
    ],
)
def test_substantivas_reais(ementa, tema):
    r = classificar(ementa, "Lei")
    assert r["tipo_impacto"] == "substantiva"
    assert tema in r["tags"]


def test_classificacao_oficial_tem_precedencia():
    r = classificar("À FAMÍLIA DA SRA. MARIA, OCORRIDO NO DIA 30 DE MAIO", "Moção", "Moção de Pesar")
    assert r["tipo_impacto"] == "simbolica"
    assert "classificação oficial" in r["motivo"]


def test_excecao_denominacao_de_cargo_e_administrativa():
    r = classificar("ALTERA A DENOMINAÇÃO DO CARGO DE ASSESSOR TÉCNICO E DÁ OUTRAS PROVIDÊNCIAS", "Lei")
    assert r["tipo_impacto"] == "substantiva"


def test_siglas_curtas_nao_casam_dentro_de_palavras():
    # "RUA" não pode casar em "ESTRUTURA"; "TEA" não pode casar em "TEATRO"
    assert "Infraestrutura e Mobilidade" not in temas_da_ementa("REFORMA A ESTRUTURA ADMINISTRATIVA")
    assert "Inclusão e Assistência" not in temas_da_ementa("APOIO AO TEATRO MUNICIPAL")


def test_leis_2026_reais(fix):
    laws = parse_laws(fix("leis_2026.json"), {})
    assert laws, "fixture real deve gerar leis"
    by = {(l["tipo"], l["numero"]): l for l in laws}
    assert by[("Lei", "1980")]["tipo_impacto"] == "simbolica"
    assert by[("Lei", "1983")]["tipo_impacto"] == "substantiva"
    assert by[("Decreto Legislativo", "58")]["tipo_impacto"] == "simbolica"  # título de cidadão honorário
    assert all(l["url"].startswith("https://camaratiangua.ce.gov.br/") for l in laws)
    # sem ID mapeado, o link cai na consulta oficial filtrada
    assert all(l["url_tipo"] == "consulta" for l in laws)


def test_proposicoes_reais(fix):
    props = parse_propositions(fix("proposicoes.json"), {}, {"CLAUDOHLEDER": 1})
    assert len(props) == 150
    mocoes = [p for p in props if p["classificacao"].startswith("Moção")]
    assert mocoes and all(p["tipo_impacto"] == "simbolica" for p in mocoes)
    # PDLs desta amostra concedem títulos de cidadão → simbólicos pela ementa
    pdl_titulos = [p for p in props if p["sigla"] == "PDL" and "TÍTULO" in p["ementa"].upper()]
    assert pdl_titulos and all(p["tipo_impacto"] == "simbolica" for p in pdl_titulos)
    indicacoes = [p for p in props if p["sigla"] == "IND"]
    assert indicacoes and all(p["tipo_impacto"] == "substantiva" for p in indicacoes)
    assert any(p["vereador_id"] == 1 for p in props) or not any(p["autor"] == "CLAUDOHLEDER" for p in props)
