"""Compras com preço fora do padrão — com itens reais de notas fiscais do SIM (TCE-CE), Tianguá e Ubajara 2026."""
import json
from datetime import date
from pathlib import Path

import httpx

from etl import precos
from etl.http import PoliteClient

FIX = Path(__file__).parent / "fixtures" / "tce" / "itens_notas_fiscais_2026_amostra.json"
HOJE = date(2026, 12, 10)
MUN = [{"ibge": "2313401", "tce": "169", "nome": "Tianguá", "slug": "tiangua"},
       {"ibge": "2313609", "tce": "172", "nome": "Ubajara", "slug": "ubajara"}]


def _por_municipio():
    raw = json.loads(FIX.read_text(encoding="utf-8"))["rsp"]["_content"]
    por = {"169": [], "172": []}
    for r in raw:
        por[r["codigo_municipio"]].extend(precos.parse_itens({"rsp": {"_content": [r]}}))
    return por


def test_parse_so_mercadorias_e_valores_em_centavos():
    itens = precos.parse_itens(FIX.read_bytes())
    raw = json.loads(FIX.read_text(encoding="utf-8"))["rsp"]["_content"]
    assert len(itens) == sum(1 for r in raw if r["tipo_nota_fiscal"] == "M") == 20
    papel = next(i for i in itens if i[5] == "Papel Higienico" and i[1] == "53")
    # [orgão, NF, emissão do empenho, nº empenho, liquidação, descrição, unidade, quantidade, valor unitário]
    assert papel == ["01", "53", "2026-02-19", "19020031", "2026-10-23", "Papel Higienico", "PACOTE", 10.0, 1690]


def test_chave_compara_descricoes_equivalentes_e_preserva_modelo():
    assert precos.chave_item("Papel Higiênico.") == precos.chave_item("PAPEL HIGIENICO") == "PAPEL HIGIENICO"
    assert precos.chave_item("Pano de Chão") == "PANO CHAO"
    assert precos.chave_item("TONER BROTHER 1602") != precos.chave_item("TONER BROTHER 1060")
    assert precos.unidade("Unidade") == precos.unidade("UND") == "UN"
    assert precos.unidade("PACOTE") == "PCT"


def test_preco_acima_da_referencia_de_outros_orgaos_e_sinalizado():
    res = precos.analisar(MUN, _por_municipio(), {}, HOJE)
    ubajara = res["camaras"]["2313609"]
    # Ubajara pagou R$ 16,90 o pacote; Tianguá pagou R$ 6,30 em 5 notas → 2,68× a mediana
    assert [(a["nota_fiscal"], a["quantidade"]) for a in ubajara["achados"]] == [("53", 10.0)]
    a = ubajara["achados"][0]
    assert a["referencia"]["mediana"] == 630 and a["referencia"]["notas"] == 5
    assert a["razao"] == 2.68
    assert a["excesso"] == (1690 - 630) * 10  # R$ 106,00 a mais nesta nota
    # as outras notas do mesmo item (6, 7 e 2 pacotes) passam da razão, mas a diferença fica abaixo de R$ 100
    assert all(e["orgao"] == "Câmara" and e["municipio"] == "Tianguá" for e in a["referencia"]["exemplos"])
    # Tianguá pagou menos que a referência: nada sinalizado
    assert res["camaras"]["2313401"]["achados"] == []


def test_compras_da_propria_camara_nao_entram_na_referencia():
    so_ubajara = {"169": [], "172": _por_municipio()["172"]}
    res = precos.analisar(MUN, so_ubajara, {}, HOJE)
    ubajara = res["camaras"]["2313609"]
    assert ubajara["itens_com_referencia"] == 0 and ubajara["achados"] == []


def test_maiores_precos_inclui_item_caro_sem_referencia():
    res = precos.analisar(MUN, _por_municipio(), {}, HOJE)
    maiores = res["camaras"]["2313609"]["maiores_precos"]
    assert maiores[0]["descricao"] == "Notebook profissional" and maiores[0]["valor_unitario"] == 4300_00
    assert maiores[0]["referencia"] is None
    valores = [m["valor_unitario"] for m in maiores]
    assert valores == sorted(valores, reverse=True)


def test_credor_vem_do_empenho_ja_mascarado():
    estados = {"2313609": {"orgao": {"2026": {"codigo": "01"}}, "empenhos": {"202602": [
        {"k": "2026-02-19|19020031", "credor": "FORNECEDOR EXEMPLO LTDA", "doc": "12.345.678/0001-90"}]}}}
    res = precos.analisar(MUN, _por_municipio(), estados, HOJE)
    a = res["camaras"]["2313609"]["achados"][0]
    assert (a["credor"], a["doc"]) == ("FORNECEDOR EXEMPLO LTDA", "12.345.678/0001-90")


def test_fila_traz_tiangua_primeiro_e_respeita_rechecagem():
    estado = {"172": {"202611": {"em": "2026-12-09T00:00:00+00:00", "status": "ok"}}}
    fila = precos.planejar(MUN, estado, HOJE)
    assert fila[0] == ("169", 2026, 11)
    assert ("172", 2026, 11) not in fila  # consultado ontem
    assert len(fila) == 2 * (11 + 12) - 1


def test_api_fora_do_ar_nao_apaga_cache_nem_saida(tmp_path):
    base, cache = tmp_path / "ce", tmp_path / "cache"
    (base / "m").mkdir(parents=True)
    (base / "municipios.json").write_text(json.dumps(MUN), encoding="utf-8")
    precos.gravar_mes(cache, "172", "202610", _por_municipio()["172"])
    precos.gravar_mes(cache, "169", "202605", _por_municipio()["169"])
    primeiro = precos.rodar(0, so_analise=True, base_ce=base, cache=cache, hoje=HOJE)
    assert primeiro["camaras"]["2313609"]["achados"]
    antes = (base / "precos.json").read_bytes()

    client = PoliteClient(min_interval=0, max_retries=0, sleep=lambda s: None,
                          transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    res = precos.rodar(5, base_ce=base, cache=cache, hoje=HOJE, client=client)
    assert res["execucao"]["interrompida_por"] == "api_indisponivel"
    assert precos.ler_mes(cache, "172", "202610") == _por_municipio()["172"]
    assert json.loads((base / "precos.json").read_bytes())["camaras"] == json.loads(antes)["camaras"]


def test_cache_vazio_nao_sobrescreve_saida(tmp_path):
    base = tmp_path / "ce"
    base.mkdir()
    (base / "municipios.json").write_text(json.dumps(MUN), encoding="utf-8")
    (base / "precos.json").write_text('{"anterior": true}', encoding="utf-8")
    precos.rodar(0, so_analise=True, base_ce=base, cache=tmp_path / "vazio", hoje=HOJE)
    assert json.loads((base / "precos.json").read_text(encoding="utf-8")) == {"anterior": True}


def test_gzip_deterministico(tmp_path):
    itens = _por_municipio()["169"]
    precos.gravar_mes(tmp_path, "169", "202605", itens)
    a = (tmp_path / "169_202605.json.gz").read_bytes()
    precos.gravar_mes(tmp_path, "169", "202605", itens)
    assert (tmp_path / "169_202605.json.gz").read_bytes() == a
