"""Coleta das 184 Câmaras do Ceará (API do TCE-CE) com amostras reais em tests/fixtures/tce/.

Nas amostras, CPFs de gestores/pagadores e de credores pessoa física foram trocados por números fictícios
e endereços/telefones removidos (LGPD); valores, nomes de empresas e estrutura são os publicados.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx

from etl import ceara
from etl.http import PoliteClient

FIX = Path(__file__).parent / "fixtures" / "tce"
HOJE = date(2026, 12, 10)


def raw(nome: str) -> bytes:
    return (FIX / nome).read_bytes()


# ---------------------------------------------------------------- leitura
def test_balancete_soma_por_elemento_e_bate_com_notas_de_pagamento():
    for mun, pago_set in (("002", 249_953_90), ("169", 943_768_53)):
        bal = ceara.parse_balancete(raw(f"{mun}_balancete_despesa_orcamentaria_202609.json"))
        pagos = ceara.parse_pagamentos(raw(f"{mun}_notas_pagamentos_202609.json"))
        assert sum(l[5] - l[6] for l in bal) == pago_set
        # duas fontes independentes do TCE fecham ao centavo
        assert sum(pagos.values()) == pago_set
        assert all(len(l) == 13 and l[0].count(".") == 3 for l in bal)


def test_balancete_traz_acumulado_do_ano():
    bal = ceara.parse_balancete(raw("169_balancete_despesa_orcamentaria_202609.json"))
    acumulado = sum(l[11] - l[12] for l in bal)
    assert acumulado == 7_995_232_34  # Tianguá, jan–set/2026
    assert acumulado > sum(l[5] - l[6] for l in bal)


def test_empenhos_mascaram_cpf_e_descartam_dados_pessoais():
    emps = ceara.parse_empenhos(raw("169_notas_empenhos_202609.json"))
    assert len(emps) == 9
    pf = [e for e in emps if e["tipo_doc"] == "cpf"]
    pj = [e for e in emps if e["tipo_doc"] == "cnpj"]
    assert len(pf) == 3 and len(pj) == 6
    assert all(e["doc"].startswith("***.") and e["doc"].endswith("-**") for e in pf)
    assert all(len(e["doc"]) == 18 for e in pj)  # 00.000.000/0000-00
    texto = json.dumps(emps)
    for proibido in ("cd_cpf_gestor", "cpf_gestor_contrato", "endereco", "fone", "cep"):
        assert proibido not in texto
    alfacon = next(e for e in emps if e["credor"].startswith("ALFACON"))
    assert alfacon["valor"] == 113_315_05 and alfacon["elemento"] == "4.4.90.51"
    assert alfacon["k"] == "2026-09-11|11090018"


def test_orgao_camara_e_encontrado_pelo_nome():
    org = ceara.parse_orgaos(raw("169_orgaos_2026.json"))
    assert org == {"codigo": "01", "nome": "Camara Municipal de Tiangua"}
    assert ceara.parse_orgaos({"rsp": {"_content": [{"codigo_orgao": "AA", "nome_orgao": "Prefeitura"}]}}) is None


def test_categoria_pelo_elemento():
    assert ceara.categoria_elemento("3.1.90.11") == "Pessoal/Folha"
    assert ceara.categoria_elemento("3.3.90.14") == "Diárias e Viagens"
    assert ceara.categoria_elemento("4.4.90.51") == "Manutenção e Obras"
    assert ceara.categoria_elemento("3.1.90.94") == "Pessoal/Folha"  # regra do grupo pessoal
    assert ceara.categoria_elemento("9.9.99.99") == "Outros"


# ---------------------------------------------------------------- fila
def _estado(orgao_ok=True, coleta=None):
    c = coleta or {}
    if orgao_ok:
        c.setdefault("orgao", {})
        for ano in (2026, 2025):
            c["orgao"][str(ano)] = {"em": "2026-12-09T00:00:00+00:00", "status": "ok"}
    return {"coleta": c, "orgao": {"2026": {"codigo": "01"}, "2025": {"codigo": "01"}}}


def test_fila_comeca_pelo_orgao_quando_desconhecido():
    fila = ceara.planejar({"A": {"coleta": {}}, "B": {"coleta": {}}}, HOJE)
    assert [(t.ibge, t.metodo, t.ano) for t in fila] == [("A", "orgao", 2026), ("B", "orgao", 2026),
                                                         ("A", "orgao", 2025), ("B", "orgao", 2025)]


def test_fila_prioriza_balancete_recente_em_rodizio():
    fila = ceara.planejar({"A": _estado(), "B": _estado()}, HOJE)
    primeiros = [(t.ibge, t.metodo, t.chave) for t in fila[:4]]
    # mês mais recente encerrado (nov/2026) para todos antes de outubro de qualquer um
    assert primeiros == [("A", "balancete", "202611"), ("B", "balancete", "202611"),
                         ("A", "balancete", "202610"), ("B", "balancete", "202610")]
    metodos = [t.metodo for t in fila]
    assert metodos.index("empenhos") > max(i for i, m in enumerate(metodos) if m == "balancete")
    # mês corrente (dez/2026) ainda não fechou: fora da fila
    assert not any(t.chave == "202612" for t in fila)
    assert len(fila) == 2 * 3 * (11 + 12)


def test_fila_traz_tiangua_primeiro_mas_rechecagem_nao_fura_fila():
    tiangua = "2313401"
    fila = ceara.planejar({"2300101": _estado(), tiangua: _estado()}, HOJE)
    n = 3 * (11 + 12)
    assert {t.ibge for t in fila[:n]} == {tiangua}  # todo o nunca consultado de Tianguá vem antes
    # já consultado e vencido: volta ao rodízio normal, atrás do que os outros nunca consultaram
    feito = {"em": "2026-12-01T00:00:00+00:00", "status": "ok"}
    coleta = {"balancete": {"202611": dict(feito)}}
    fila = ceara.planejar({"2300101": _estado(), tiangua: _estado(coleta=coleta)}, HOJE)
    chaves = [(t.ibge, t.metodo, t.chave) for t in fila]
    assert chaves.index((tiangua, "balancete", "202611")) > chaves.index(("2300101", "pagamentos", "202501"))


def test_fila_respeita_rechecagem():
    em = lambda d: f"2026-12-{d:02d}T00:00:00+00:00"  # noqa: E731
    coleta = {
        "balancete": {
            "202611": {"em": em(9), "status": "vazio"},   # recente e vazio: espera 3 dias
            "202610": {"em": em(1), "status": "ok"},      # recente com dados: refaz após 7 dias
            "202501": {"em": em(1), "status": "ok"},      # antigo: só após 45 dias
        }
    }
    fila = {(t.metodo, t.chave) for t in ceara.planejar({"A": _estado(coleta=coleta)}, HOJE)}
    assert ("balancete", "202611") not in fila
    assert ("balancete", "202610") in fila
    assert ("balancete", "202501") not in fila
    # nunca consultado sempre entra, e antes do que é só rechecagem
    ordem = [(t.metodo, t.chave) for t in ceara.planejar({"A": _estado(coleta=coleta)}, HOJE)]
    assert ordem.index(("balancete", "202609")) < ordem.index(("balancete", "202610"))


def test_sem_orgao_nao_consulta_despesas():
    fila = ceara.planejar({"A": _estado(orgao_ok=False)}, HOJE)
    assert {t.metodo for t in fila} == {"orgao"}


# ---------------------------------------------------------------- resumo
def _estado_tiangua():
    est = {
        "municipio": {"ibge": "2313401", "tce": "169", "nome": "Tianguá", "slug": "tiangua",
                      "populacao": 87757, "populacao_ano": 2026, "populacao_serie": {}},
        "orgao": {"2026": {"codigo": "01", "nome": "Camara Municipal de Tiangua"}},
        "coleta": {"balancete": {"202609": {"em": "2026-12-10T00:00:00+00:00", "status": "ok"}},
                   "empenhos": {"202609": {"em": "2026-12-10T00:00:00+00:00", "status": "ok"}},
                   "pagamentos": {"202609": {"em": "2026-12-10T00:00:00+00:00", "status": "ok"}}},
        "balancete": {"202609": ceara.parse_balancete(raw("169_balancete_despesa_orcamentaria_202609.json"))},
        "empenhos": {"202609": ceara.parse_empenhos(raw("169_notas_empenhos_202609.json"))},
        "pagamentos": {"202609": ceara.parse_pagamentos(raw("169_notas_pagamentos_202609.json"))},
    }
    return est


def test_resumo_usa_acumulado_do_ultimo_mes_mesmo_com_meses_faltando():
    r = ceara.montar_resumo(_estado_tiangua(), HOJE)
    a = r["anos"]["2026"]
    assert a["ultimo_mes"] == 9
    assert a["acumulado"]["pago"] == 7_995_232_34
    assert a["meses"][8]["pago"] == 943_768_53
    assert a["meses"][7]["consultado"] is False and a["meses"][7]["pago"] is None  # não inventa agosto
    assert sum(a["categorias"].values()) == a["acumulado"]["pago"]
    assert a["categorias"]["Pessoal/Folha"] > 0
    # sem o balancete do mesmo mês de 2025, não há comparação
    assert r["comparacao_ano_anterior"] is None


def test_credores_juntam_pagamento_ao_empenho():
    c = ceara.montar_resumo(_estado_tiangua(), HOJE)["anos"]["2026"]["credores"]
    nomes = {x["credor"]: x for x in c["top"]}
    alfacon = next(v for k, v in nomes.items() if k.startswith("ALFACON"))
    assert alfacon["empenhado"] == 113_315_05
    # pagamentos de empenhos de outros meses (ex.: folha empenhada em janeiro) não têm credor nesta amostra
    assert c["pago_sem_empenho_identificado"] > 0
    assert c["pago_sem_empenho_identificado"] + sum(x["pago"] for x in c["top"]) <= 943_768_53


def test_comparacao_mesmo_periodo():
    est = _estado_tiangua()
    linhas = [list(l) for l in est["balancete"]["202609"]]
    for l in linhas:  # ano anterior fictício = metade do atual, só para conferir a conta
        l[11] //= 2
        l[12] //= 2
    est["balancete"]["202509"] = linhas
    r = ceara.montar_resumo(est, HOJE)["comparacao_ano_anterior"]
    assert r["periodo"] == "jan–set"
    assert 0.99 < r["variacao"] < 1.01


def test_poda_descarta_exercicio_fora_da_janela(tmp_path):
    est = _estado_tiangua()
    est["balancete"]["202409"] = est["balancete"]["202609"]
    est["coleta"]["balancete"]["202409"] = {"em": "2026-01-01T00:00:00+00:00", "status": "ok"}
    ceara.salvar_estado(est, tmp_path, HOJE)
    salvo = json.loads((tmp_path / "m" / "2313401.json").read_text(encoding="utf-8"))
    assert "202409" not in salvo["balancete"] and "202409" not in salvo["coleta"]["balancete"]
    # sem mudança no resumo, não regrava (evita commit diário sem novidade)
    assert ceara.salvar_estado(salvo, tmp_path, HOJE, forcar=False) is False


def test_corte_comum_80_por_cento():
    entradas = [{"anos": {"2026": {"ultimo_mes": m}}} for m in [11] * 7 + [10, 9, 3]]
    assert ceara.corte_comum(entradas, 2026) == 10


# ---------------------------------------------------------------- execução fim a fim (rede simulada com respostas reais)
def test_rodar_com_falha_preserva_dado_anterior(tmp_path):
    municipios = [{"ibge": "2313401", "tce": "169", "nome": "Tianguá", "slug": "tiangua", "populacao": 87757,
                   "populacao_ano": 2026, "populacao_serie": {"2026": 87757}}]
    (tmp_path / "municipios.json").write_text(json.dumps(municipios), encoding="utf-8")
    est = _estado_tiangua()
    est["coleta"]["orgao"] = {a: {"em": "2026-12-10T00:00:00+00:00", "status": "ok"} for a in ("2026", "2025")}
    est["orgao"]["2025"] = {"codigo": "01", "nome": "Camara Municipal de Tiangua"}
    ceara.salvar_estado(est, tmp_path, HOJE)

    def handler(request: httpx.Request) -> httpx.Response:
        if "municipios.json" in request.url.path or "ibge" in request.url.host:
            return httpx.Response(500)
        return httpx.Response(503)  # API fora do ar

    client = PoliteClient(min_interval=0, max_retries=0, transport=httpx.MockTransport(handler), sleep=lambda s: None)
    indice = ceara.rodar(5, base=tmp_path, hoje=HOJE, client=client)
    assert indice["execucao"]["interrompida_por"] == "api_indisponivel"
    salvo = json.loads((tmp_path / "m" / "2313401.json").read_text(encoding="utf-8"))
    assert salvo["balancete"]["202609"] == est["balancete"]["202609"]  # nada apagado
    entrada = indice["municipios"][0]
    assert entrada["anos"]["2026"]["pago"] == 7_995_232_34


def test_rodar_do_zero_descobre_orgao_e_coleta_em_paralelo(tmp_path):
    """Sem nada coletado: a mesma execução acha o órgão, replaneja e baixa as despesas (3 em paralelo)."""
    municipios = [{"ibge": "2313401", "tce": "169", "nome": "Tianguá", "slug": "tiangua", "populacao": 87757,
                   "populacao_ano": 2026, "populacao_serie": {"2026": 87757}}]
    (tmp_path / "municipios.json").write_text(json.dumps(municipios), encoding="utf-8")
    vazio = json.dumps({"rsp": {"_content": []}}).encode()
    pedidos = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = request.url
        pedidos.append(url.path)
        if "municipios.json" in url.path or "ibge" in url.host:
            return httpx.Response(500)
        tipo = {"content-type": "application/json"}
        if url.path.endswith("orgaos.json"):
            return httpx.Response(200, headers=tipo, content=raw("169_orgaos_2026.json"))
        assert url.params["codigo_orgao"] == "01"
        if url.path.endswith("balancete_despesa_orcamentaria.json") and url.params["data_referencia"] == "202609":
            return httpx.Response(200, headers=tipo, content=raw("169_balancete_despesa_orcamentaria_202609.json"))
        return httpx.Response(200, headers=tipo, content=vazio)

    client = PoliteClient(min_interval=0, max_retries=0, transport=httpx.MockTransport(handler), sleep=lambda s: None)
    hoje = date(2026, 10, 15)
    indice = ceara.rodar(5, base=tmp_path, hoje=hoje, client=client, paralelo=3)
    assert indice["execucao"]["interrompida_por"] == "fila_concluida"
    assert indice["execucao"]["falhas"] == 0
    # 2 órgãos + 3 métodos × (9 meses de 2026 + 12 de 2025)
    assert indice["execucao"]["consultas"] == 2 + 3 * 21
    assert indice["carga"]["consultas_feitas"] == indice["carga"]["consultas_previstas"] == 63
    entrada = indice["municipios"][0]
    assert entrada["anos"]["2026"]["pago"] == 7_995_232_34
    assert entrada["anos"]["2026"]["ultimo_mes"] == 9
    # rodar de novo no mesmo dia não repete nada
    pedidos.clear()
    indice2 = ceara.rodar(5, base=tmp_path, hoje=hoje, client=client, paralelo=3)
    assert indice2["execucao"]["consultas"] == 0
    assert not [p for p in pedidos if "sim/1_0" in p and "municipios" not in p]


def test_recorte_serra_da_ibiapaba(tmp_path):
    """Só os 9 municípios da Região de Planejamento entram na coleta e no índice."""
    assert len(ceara.REGIAO_IBGE) == 9 and "2313401" in ceara.REGIAO_IBGE
    municipios = [
        {"ibge": "2313401", "tce": "169", "nome": "Tianguá", "slug": "tiangua", "populacao": 87757, "populacao_ano": 2026, "populacao_serie": {}},
        {"ibge": "2300101", "tce": "002", "nome": "Abaiara", "slug": "abaiara", "populacao": 10258, "populacao_ano": 2026, "populacao_serie": {}},
    ]
    (tmp_path / "municipios.json").write_text(json.dumps(municipios), encoding="utf-8")
    indice = ceara.rodar(0, base=tmp_path, hoje=HOJE, so_indice=True)
    assert [e["slug"] for e in indice["municipios"]] == ["tiangua"]
    assert indice["regiao"]["nome"] == "Serra da Ibiapaba"
    todos = ceara.rodar(0, base=tmp_path, hoje=HOJE, so_indice=True, regiao=None)
    assert [e["slug"] for e in todos["municipios"]] == ["tiangua", "abaiara"] and todos["regiao"] is None


def test_resposta_com_barra_invertida_solta_e_lida():
    """Resposta real do TCE (município 149, 2026) com "Secretaria de Educacao \\ FME": JSON inválido na origem."""
    conteudo = raw("149_orgaos_2026_barra_invalida.json")
    try:
        json.loads(conteudo)
        raise AssertionError("a amostra deveria ser JSON inválido")
    except json.JSONDecodeError:
        pass
    linhas = ceara._rows(conteudo)
    assert any("FME" in r["nome_orgao"] and "\\" in r["nome_orgao"] for r in linhas)
    assert ceara.parse_orgaos(conteudo)["codigo"] == "01"


def test_resposta_ilegivel_vira_falha_de_coleta():
    import pytest
    from etl.http import FetchError

    with pytest.raises(FetchError):
        ceara._rows(b"<html>erro</html>")


def test_correcao_de_barra_preserva_escapes_validos():
    texto = r'{"a":"x \\ y \ z","b":"\"q\" \n \u00e9"}'
    assert json.loads(ceara._corrigir_barras(texto)) == {"a": "x \\ y \\ z", "b": '"q" \n é'}


def test_resposta_com_caractere_de_controle_no_texto_e_lida():
    """Itens de nota fiscal de Croatá (2026) trazem tabulação e quebra de linha cruas dentro da descrição."""
    conteudo = '{"rsp": {"_content": [{"descricao1_item": "CAFE\tEM PO\n250G"}]}}'.encode()
    assert ceara._rows(conteudo) == [{"descricao1_item": "CAFE\tEM PO\n250G"}]
