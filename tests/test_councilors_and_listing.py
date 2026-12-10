from datetime import date

from etl import listing
from etl.councilor_aliases import AliasResolver
from etl.sources.councilors import parse_councilor_list, parse_diarias, parse_mesa, parse_profile
from etl.sources.finance import parse_contracts


def test_lista_legislatura_atual(fix):
    cs = parse_councilor_list(fix("parlamentares.html"))
    assert len(cs) == 17
    nomes = {c["nome_parlamentar"] for c in cs}
    assert {"BETÃO", "CLAUDOHLEDER", "ZÉLIA COSTA"} <= nomes
    assert "MARCONES FERNANDES" not in nomes  # legislatura anterior
    c = next(c for c in cs if c["id"] == 1)
    assert c["partido"] == "PSDB" and c["foto"].startswith("https://")


def test_perfil_nome_civil(fix):
    p = parse_profile(fix("perfil_1.html"))
    assert p["nome_civil"] == "JOSÉ CLAUDOHELDER CARDOSO DE VASCONCELOS"


def test_mesa_diretora_atual(fix):
    mesa = parse_mesa(fix("mesa_diretora.html"))
    assert mesa["DR ELVES LIMA"] == "Presidente"
    assert mesa["NADIR NUNES"] == "Vice-Presidente"


def test_diarias_so_com_match_exato(fix):
    cs = parse_councilor_list(fix("parlamentares.html"))
    for c in cs:
        if c["id"] == 1:
            c["nome_civil"] = "JOSÉ CLAUDOHELDER CARDOSO DE VASCONCELOS"
    por, nao = parse_diarias(fix("diarias.json"), AliasResolver(cs))
    # motorista e servidores nunca são atribuídos a vereador
    assert set(por) <= {c["id"] for c in cs}
    for regs in por.values():
        assert all(r["valor"] >= 0 for r in regs)


def test_listagens_reais(fix):
    from bs4 import BeautifulSoup

    def rows(name, parser):
        soup = BeautifulSoup(fix(name), "lxml")
        return [parser(tr) for tr in soup.select("table tbody tr") if parser(tr)]

    props = rows("proposicoes_lista.html", listing.parse_proposicao_row)
    assert props and props[0][0].endswith("|2026") and props[0][1].isdigit()
    normas = rows("legislacao_lista.html", listing.parse_norma_row)
    assert ("LEI|1983|2026", "2389") in normas or any(k == "LEI|1983|2026" for k, _ in normas)
    contratos = rows("contratos_lista.html", listing.parse_contrato_row)
    assert contratos[0] == ("2026101500041", "1884") or contratos[0][0] == "2026101500041"
    sess = rows("sessoes_lista.html", listing.parse_sessao_row)
    assert sess[0][1]["data"] == "2026-12-07" and sess[0][1]["id"] == 194


def test_contratos_reais(fix):
    out = parse_contracts(fix("contratos.json"), {"2026101500041": "1884"}, date(2026, 12, 9), 2020)
    c = next(c for c in out if c["numero"] == "2026101500041")
    assert c["vigente"] and c["valor_atualizado"] == 457362.0
    assert c["url"].endswith("/contratos/1884/resumo/") and c["url_tipo"] == "detalhe"
    assert c["documento"] == "49.410.635/0001-56"
