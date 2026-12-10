"""Sessões: presença (4 estados), votos nominais × simbólicos, presidente e PDF sem texto.

Todos os HTMLs e trechos de ata são reais (portal da Câmara, coletados em 09/12/2026).
"""
from etl.councilor_aliases import AliasResolver
from etl.sessions import (
    analisar_pdf,
    analisar_texto_ata,
    derivar_votos_unanimidade,
    montar_sessao,
    normalizar_votos,
    parse_ata_page,
    parse_presence,
    parse_results,
)
from etl.sources.councilors import parse_councilor_list
from tests.conftest import blank_pdf_bytes

URL = "https://camaratiangua.ce.gov.br/atividade-legislativa/sessoes/0/parlamentares/presenca/"


def _resolver(fix):
    cs = parse_councilor_list(fix("parlamentares.html"))
    return AliasResolver(cs), {c["nome_parlamentar"]: c["id"] for c in cs}


def test_presenca_todos_presentes(fix):
    p = parse_presence(fix("sessao_194_presenca.html"), URL)
    assert len(p) == 17
    assert {x["estado"] for x in p} == {"presente"}


def test_ausencia_nao_justificada(fix):
    p = {x["nome"]: x for x in parse_presence(fix("sessao_190_presenca.html"), URL)}
    elves = p["DR. ELVES LIMA"]
    assert elves["estado"] == "ausencia_nao_justificada"
    assert elves["motivo_justificativa"] is None
    assert "Sem justificativa" in elves["trecho_oficial"]["texto"]
    assert sum(1 for x in p.values() if x["estado"] == "presente") == 16


def test_ausencia_justificada_le_motivo(fix):
    # mesma estrutura do painel real; o ícone fa-user-xmark com texto ≠ "Sem justificativa" é justificativa
    html = fix("sessao_190_presenca.html").replace("Sem justificativa", "Atestado médico", 1)
    elves = {x["nome"]: x for x in parse_presence(html, URL)}["DR. ELVES LIMA"]
    assert elves["estado"] == "ausencia_justificada"
    assert elves["motivo_justificativa"] == "Atestado médico"


def test_afastado_nao_vira_falta(fix):
    p = {x["nome"]: x for x in parse_presence(fix("sessao_175_presenca.html"), URL)}
    assert p["KEILA ARAGÃO"]["estado"] == "nao_consta"
    assert p["KEILA ARAGÃO"]["motivo_justificativa"] == "Afastado"


def test_votacao_nominal_e_presidente_que_nao_vota(fix):
    resolver, ids = _resolver(fix)
    vots = parse_results(fix("sessao_194_resultados.html"), "u")
    assert len(vots) == 2
    v = vots[0]
    assert v["materia_numero"] == 99 and v["materia_ano"] == 2026
    assert v["tipo_votacao"] == "nominal" and v["resultado"] == "aprovado"
    assert v["presidente"] == "DR. ELVES LIMA"
    votos = {x["nome"]: x for x in normalizar_votos(v, resolver)}
    assert votos["DR. ELVES LIMA"]["voto"] == "nao_votou_presidencia"
    assert votos["NADIR NUNES"]["voto"] == "abstencao"
    assert votos["BETÃO"]["voto"] == "sim"
    assert all(x["origem_voto"] == "nominal_explicita" for x in votos.values())
    assert votos["NADIR NUNES"]["vereador_id"] == ids["NADIR NUNES"]
    assert sum(1 for x in votos.values() if x["voto"] == "sim") == v["placar_painel"]["sim"] == 15


def test_votacao_simbolica_nao_gera_voto_individual(fix):
    resolver, _ = _resolver(fix)
    v = parse_results(fix("sessao_194_resultados.html"), "u")[0]
    v["tipo_votacao"] = "simbolica"
    assert normalizar_votos(v, resolver) == []


def test_ata_pagina_publicada_e_nao_publicada(fix):
    assert parse_ata_page(fix("sessao_190_ata.html"))["publicada"] is False
    a = parse_ata_page(fix("sessao_175_ata.html"))
    assert a["publicada"] and a["url_ata_pdf"].endswith(".pdf")


def test_trechos_reais_da_ata(fix):
    ata = fix("ata_175_paginas.json")
    paginas = [""] * 14
    paginas[0] = ata["paginas"]["1"]
    paginas[12] = ata["paginas"]["13"]
    r = analisar_texto_ata(paginas)
    assert r["status"] == "pdf_texto"
    assert r["trecho_presenca"]["pagina"] == 1
    assert len(r["trecho_presenca"]["texto"]) <= 280
    assert any("Nadir Nunes" in n for n in r["presentes_nomes"])
    delib = {(d["materia_numero"], d["materia_ano"]): d for d in r["deliberacoes"]}
    assert (33, 2026) in delib and (38, 2026) in delib
    d38 = delib[(38, 2026)]
    assert d38["pagina"] == 13 and len(d38["texto"]) <= 280
    # "dezesseis votos favoráveis, nenhum desfavorável" NÃO é a expressão literal "por unanimidade"
    assert d38["unanimidade_literal"] is False
    assert derivar_votos_unanimidade(d38, [{"nome": "X", "estado": "presente", "vereador_id": 1}], True) == []


def test_unanimidade_literal_exige_presenca_verificada():
    delib = {"unanimidade_literal": True}
    pres = [
        {"nome": "A", "estado": "presente", "vereador_id": 1},
        {"nome": "B", "estado": "ausencia_nao_justificada", "vereador_id": 2},
    ]
    votos = derivar_votos_unanimidade(delib, pres, verificada=True)
    assert votos == [{"vereador_id": 1, "nome": "A", "voto": "sim", "origem_voto": "unanimidade_em_ata"}]
    assert derivar_votos_unanimidade(delib, pres, verificada=False) == []


def test_aprovado_por_maioria_nao_e_unanimidade():
    texto = "Projeto de Lei Ordinária nº 010 de 2026, que DISPÕE SOBRE X, aprovado por maioria."
    r = analisar_texto_ata([texto + " " + "x" * 300])
    d = r["deliberacoes"][0]
    assert d["maioria_literal"] and not d["unanimidade_literal"]


def test_pdf_sem_camada_de_texto(fix):
    resolver, _ = _resolver(fix)
    analise = analisar_pdf(blank_pdf_bytes())
    assert analise["status"] == "pdf_imagem_sem_texto"
    meta = {"id": 1, "titulo": "1ª Sessão Ordinária", "data": "2026-01-01"}
    s = montar_sessao(meta, None, None, {"publicada": True, "url_ata_pdf": "https://x/ata.pdf"}, analise, resolver)
    assert s["status_leitura"] == "pdf_imagem_sem_texto"
    assert s["sem_dados_verificaveis"] is True
    assert s["presenca"] == []  # ninguém é marcado ausente
    assert s["resumo_presenca"]["ausencia_nao_justificada"] == 0


def test_sessao_estruturada_completa(fix):
    resolver, _ = _resolver(fix)
    meta = {"id": 194, "titulo": "9ª Sessão Extraordinária do 2º Período", "data": "2026-12-07"}
    s = montar_sessao(
        meta,
        fix("sessao_194_presenca.html"),
        fix("sessao_194_resultados.html"),
        parse_ata_page(fix("sessao_190_ata.html")),
        None,
        resolver,
    )
    assert s["tipo"] == "extraordinaria"
    assert s["status_leitura"] == "estruturado" and not s["sem_dados_verificaveis"]
    assert s["status_ata"] == "ata_nao_publicada"
    assert s["resumo_presenca"]["presente"] == 17
    v = s["votacoes"][0]
    assert v["houve_divergencia"] is True  # houve 1 abstenção
    assert v["trecho_oficial"]["fonte"] == "painel_resultados" and len(v["trecho_oficial"]["texto"]) <= 280
    assert all(p["vereador_id"] for p in s["presenca"])


def test_painel_de_presenca_contraditorio_nao_vira_falta(fix):
    """Sessão 167 (real): painel marca os 17 como 'Sem justificativa', mas há votos nominais 'Sim'."""
    resolver, ids = _resolver(fix)
    meta = {"id": 167, "titulo": "8ª Sessão Extraordinária do 2º Período", "data": "2025-12-29"}
    s = montar_sessao(
        meta,
        fix("sessao_167_presenca.html"),
        fix("sessao_167_resultados.html"),
        parse_ata_page(fix("sessao_190_ata.html")),
        None,
        resolver,
    )
    assert any(x["voto"] == "sim" for v in s["votacoes"] for x in v["votos"])
    assert s["sem_dados_verificaveis"] is True  # sai do denominador da presença
    assert "não verificável" in s["alerta_qualidade"]
    votantes = {x["vereador_id"] for v in s["votacoes"] for x in v["votos"] if x["voto"] == "sim"}
    for p in s["presenca"]:
        if p["vereador_id"] in votantes:
            assert p["estado"] == "nao_consta" and p["inconsistencia"]
