"""Câmaras Municipais da Serra da Ibiapaba (CE) — execução orçamentária das 9 Câmaras pela API do TCE-CE (SIM).

Uso:  python -m etl.ceara --minutos 60            (coleta incremental com orçamento de tempo)
      python -m etl.ceara --so-indice              (só recalcula os resumos a partir do que já foi coletado)
      python -m etl.ceara --municipios 169 172     (limita a municípios pelo código TCE)

Recorte: os 9 municípios da Região de Planejamento Serra da Ibiapaba (Lei Complementar estadual nº 154/2015,
IPECE). O código serve para qualquer município do Ceará: basta mudar ``REGIAO_IBGE``.

Como funciona
-------------
Não há um portal único com os dados das Câmaras; o TCE-CE recebe de todas, todo mês, a prestação de contas
do SIM e a expõe numa API pública e uniforme. Para cada Câmara (órgão "Câmara Municipal" do município) e
cada mês, consultamos três métodos:

- ``balancete_despesa_orcamentaria`` — totais do mês **e acumulados no ano** (empenhado, liquidado, pago),
  por elemento de despesa. Um único balancete recente já dá o total do ano, por isso vem primeiro na fila.
- ``notas_empenhos`` — cada empenho com o credor (nome e CPF/CNPJ).
- ``notas_pagamentos`` — cada pagamento, ligado ao empenho; permite somar o que cada credor recebeu.

A carga completa são ~650 consultas a uma API que leva de 2 a 18 s por resposta. Por isso a coleta é uma
**fila com prioridade e orçamento de tempo**: cada execução continua de onde a anterior parou, e o estado de
cada consulta (quando foi feita e se veio vazia) fica gravado no próprio arquivo do município.

Regras
------
- 1 requisição por vez, intervalo mínimo por host (``PoliteClient``) e User-Agent identificável.
- Falha de rede nunca apaga dado já coletado: o mês fica com a cópia anterior e é tentado de novo depois.
- LGPD: a API devolve CPF completo de credores, ordenadores e pagadores. Guardamos só o nome do credor e o
  documento mascarado (``***.456.789-**``); CNPJ (pessoa jurídica) é público e fica inteiro. CPFs de gestores
  e pagadores, endereços e telefones são descartados na leitura.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import config
from .http import FetchError, PoliteClient
from .mappings import categorizar_despesa
from .normalize import clean_supplier_name, clean_text, format_documento, name_key, strip_accents, to_cents
from .storage import load_json, write_json_atomic

log = logging.getLogger("etl.ceara")

TCE = config.TCE_API
IBGE_POP = "https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/-2/variaveis/9324"
DIR = config.DATA_DIR / "ce"
VERSAO = 1
MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

# Ordem de prioridade dos métodos (0 vem antes)
METODOS = {
    "orgao": 0,
    "balancete": 1,
    "empenhos": 2,
    "pagamentos": 3,
}
# Colunas do balancete guardadas por elemento: (no mês) e (acumulado até o mês)
COLS_BAL = [
    "empenhado", "anulado", "liquidado", "estorno_liquidacao", "pago", "estorno_pagamento",
]
CAMPOS_BAL = {
    "empenhado": "valor_empenhado_{}",
    "anulado": "valor_anulacoes_empenhos_{}",
    "liquidado": "valor_liquidado_{}",
    "estorno_liquidacao": "valor_estornos_liquidacao_{}",
    "pago": "valor_pago_{}",
    "estorno_pagamento": "valor_estornos_pagos_{}",
}


def agora_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def slugify(nome: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", strip_accents(nome).lower()).strip("-")


def ym(ano: int, mes: int) -> str:
    return f"{ano}{mes:02d}"


def idade_meses(ano: int, mes: int, hoje: date) -> int:
    return (hoje.year - ano) * 12 + (hoje.month - mes)


# ---------------------------------------------------------------------------- leitura (parse) — puro, testável
_ESCAPE = re.compile(r"\\(.?)", re.S)


def _corrigir_barras(texto: str) -> str:
    """Lê os escapes da esquerda para a direita (cada barra consome o caractere seguinte): escapes válidos,
    inclusive \\\\, ficam como estão; barra solta vira barra escapada."""
    return _ESCAPE.sub(lambda m: m.group(0) if m.group(1) and m.group(1) in '"\\/bfnrtu' else "\\\\" + m.group(1), texto)


def _rows(payload: bytes | str | dict) -> list[dict]:
    """Linhas de uma resposta do SIM. O TCE às vezes publica texto com barra invertida solta (ex.:
    "Secretaria de Educacao \\ FME") ou quebra de linha/tabulação crua dentro de um texto, o que não é JSON
    válido: a barra é escapada, os caracteres de controle são aceitos (``strict=False``) e a leitura segue.
    Se ainda assim não der para ler, vira FetchError (a consulta conta como falha e é refeita depois)."""
    if isinstance(payload, dict):
        d = payload
    else:
        texto = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload
        try:
            d = json.loads(texto, strict=False)
        except json.JSONDecodeError:
            try:
                d = json.loads(_corrigir_barras(texto), strict=False)
            except json.JSONDecodeError as exc:
                raise FetchError(f"Resposta do TCE-CE não é JSON válido: {exc}") from exc
    return (d.get("rsp") or {}).get("_content") or []


def elemento_codigo(cod: str) -> str:
    """'33903900' → '3.3.90.39' (categoria.grupo.modalidade.elemento)."""
    c = re.sub(r"\D", "", cod or "")
    return f"{c[0]}.{c[1]}.{c[2:4]}.{c[4:6]}" if len(c) >= 6 else ""


def categoria_elemento(elemento: str) -> str:
    return categorizar_despesa(f"{elemento}.00 - ", "")[0] if elemento else "Outros"


def parse_orgaos(payload) -> dict | None:
    """Acha o órgão Câmara Municipal na lista de órgãos do município."""
    candidatos = []
    for r in _rows(payload):
        nome = clean_text(r.get("nome_orgao"))
        if "CAMARA" in strip_accents(nome).upper():
            candidatos.append({"codigo": str(r.get("codigo_orgao")).strip(), "nome": nome})
    if not candidatos:
        return None
    candidatos.sort(key=lambda c: (c["codigo"] != "01", c["codigo"]))
    return candidatos[0]


def parse_balancete(payload) -> list[list]:
    """Soma por elemento de despesa. Linha: [elemento, *no_mes(6), *ate_mes(6)] em centavos."""
    soma: dict[str, list[int]] = defaultdict(lambda: [0] * 12)
    for r in _rows(payload):
        el = elemento_codigo(r.get("codigo_elemento_despesa"))
        if not el:
            continue
        acc = soma[el]
        for i, col in enumerate(COLS_BAL):
            acc[i] += to_cents(r.get(CAMPOS_BAL[col].format("no_mes")) or "0")
            acc[6 + i] += to_cents(r.get(CAMPOS_BAL[col].format("ate_mes")) or "0")
    return [[el, *v] for el, v in sorted(soma.items()) if any(v)]


def chave_empenho(data_emissao: str, numero: str) -> str:
    return f"{(data_emissao or '')[:10]}|{str(numero or '').strip()}"


def parse_empenhos(payload) -> list[dict]:
    out = []
    for r in _rows(payload):
        doc, tipo = format_documento(r.get("numero_documento_negociante"))
        out.append(
            {
                "k": chave_empenho(r.get("data_emissao_empenho"), r.get("numero_empenho")),
                "data": (r.get("data_emissao_empenho") or "")[:10],
                "credor": clean_supplier_name(r.get("nome_negociante")) or "NÃO INFORMADO NA FONTE",
                "doc": doc,
                "tipo_doc": tipo,
                "elemento": elemento_codigo(r.get("codigo_elemento_despesa")),
                "valor": to_cents(r.get("valor_empenhado") or "0"),
                "historico": clean_text(r.get("descricao_empenho"))[:240],
                "modalidade": clean_text(r.get("modalidade_empenho")) or None,
                "licitacao": clean_text(r.get("numero_licitacao")) or None,
                "contrato": clean_text(r.get("numero_contrato")) or None,
            }
        )
    return out


def parse_pagamentos(payload) -> dict[str, int]:
    """Total pago no mês por empenho (estornos descontados)."""
    por_empenho: dict[str, int] = defaultdict(int)
    for r in _rows(payload):
        v = to_cents(r.get("valor_nota_pagamento") or "0")
        if str(r.get("estado_de_estornado") or "0").strip() not in ("0", ""):
            v = -v
        por_empenho[chave_empenho(r.get("data_emissao_empenho"), r.get("numero_empenho"))] += v
    return dict(por_empenho)


# ---------------------------------------------------------------------------- fila de coleta
@dataclass(frozen=True)
class Tarefa:
    ibge: str
    metodo: str
    ano: int
    mes: int  # 0 para "orgao"

    @property
    def chave(self) -> str:
        return str(self.ano) if self.metodo == "orgao" else ym(self.ano, self.mes)


def exercicios(hoje: date) -> list[int]:
    return [hoje.year, hoje.year - 1]


def meses_do_exercicio(ano: int, hoje: date) -> list[int]:
    """Meses já encerrados (o SIM é enviado depois do fim do mês)."""
    if ano < hoje.year:
        return list(range(1, 13))
    return list(range(1, hoje.month))


def vencida(registro: dict | None, ano: int, mes: int, hoje: date) -> bool:
    """Se a consulta deve ser (re)feita hoje."""
    if not registro:
        return True
    feito = datetime.fromisoformat(registro["em"]).date()
    dias = (hoje - feito).days
    if mes == 0:  # órgão: muda raramente
        return dias >= 90
    idade = idade_meses(ano, mes, hoje)
    if registro.get("status") == "vazio":
        # mês recente ainda não enviado ao TCE: tentar de novo em poucos dias
        return dias >= (3 if idade <= 4 else 30)
    return dias >= (7 if idade <= 3 else 45)


PRIORITARIOS = {"2313401"}  # IBGE de Tianguá

# Região de Planejamento Serra da Ibiapaba — Lei Complementar estadual nº 154/2015 (IPECE)
REGIAO_NOME = "Serra da Ibiapaba"
REGIAO_FONTE = "Região de Planejamento definida pela Lei Complementar estadual nº 154/2015 (IPECE)"
REGIAO_IBGE = frozenset({
    "2303402",  # Carnaubal
    "2304236",  # Croatá
    "2305001",  # Guaraciaba do Norte
    "2305308",  # Ibiapina
    "2305803",  # Ipu
    "2312304",  # São Benedito
    "2313401",  # Tianguá
    "2313609",  # Ubajara
    "2314102",  # Viçosa do Ceará
})


def planejar(estados: dict[str, dict], hoje: date) -> list[Tarefa]:
    """Lista ordenada do que fazer: primeiro o nunca consultado, depois o vencido.

    Dentro de cada grupo: órgão → balancete → empenhos → pagamentos; exercício atual antes do anterior;
    mês mais recente primeiro; e rodízio entre municípios (todos recebem o mês X antes de qualquer um
    receber o mês X-1). Tianguá, a Câmara principal do portal, fura a fila do que nunca foi consultado.
    """
    pend = []
    for ordem_mun, (ibge, est) in enumerate(sorted(estados.items())):
        coleta = est.get("coleta", {})
        vez = 0 if ibge in PRIORITARIOS else 1
        for idx_ano, ano in enumerate(exercicios(hoje)):
            orgao_reg = coleta.get("orgao", {}).get(str(ano))
            if vencida(orgao_reg, ano, 0, hoje):
                pend.append(((orgao_reg is not None), vez, 0, idx_ano, 0, ordem_mun, Tarefa(ibge, "orgao", ano, 0)))
            orgao_ok = orgao_reg and orgao_reg.get("status") == "ok"
            if not orgao_ok:
                continue  # sem o código do órgão não dá para consultar o resto
            for metodo in ("balancete", "empenhos", "pagamentos"):
                for mes in meses_do_exercicio(ano, hoje):
                    reg = coleta.get(metodo, {}).get(ym(ano, mes))
                    if vencida(reg, ano, mes, hoje):
                        pend.append(
                            ((reg is not None), vez, METODOS[metodo], idx_ano, -mes, ordem_mun, Tarefa(ibge, metodo, ano, mes))
                        )
    pend.sort(key=lambda t: t[:6])
    return [t[-1] for t in pend]


# ---------------------------------------------------------------------------- execução de uma tarefa
def buscar(client: PoliteClient, tce: str, codigo_orgao: str | None, t: Tarefa):
    """Só rede e leitura (roda em thread). Devolve o dado já limpo; não toca no estado. Levanta FetchError."""
    base = {"codigo_municipio": tce, "exercicio_orcamento": f"{t.ano}00"}
    if t.metodo == "orgao":
        return parse_orgaos(client.get(f"{TCE}/orgaos.json", expect="json", params=base).content)
    params = {**base, "codigo_orgao": codigo_orgao}
    if t.metodo == "balancete":
        resp = client.get(f"{TCE}/balancete_despesa_orcamentaria.json", expect="json",
                          params={**params, "data_referencia": t.chave})
        return parse_balancete(resp.content)
    if t.metodo == "empenhos":
        resp = client.get(f"{TCE}/notas_empenhos.json", expect="json",
                          params={**params, "data_referencia_empenho": t.chave})
        return parse_empenhos(resp.content)
    resp = client.get(f"{TCE}/notas_pagamentos.json", expect="json", params={**params, "data_referencia": t.chave})
    return parse_pagamentos(resp.content)


def aplicar(est: dict, t: Tarefa, dado) -> str:
    """Grava o resultado no estado do município. Retorna 'ok' | 'vazio'."""
    coleta = est.setdefault("coleta", {}).setdefault(t.metodo, {})
    status = "ok" if dado else "vazio"
    if t.metodo == "orgao":
        est.setdefault("orgao", {})[t.chave] = dado
        coleta[t.chave] = {"em": agora_iso(), "status": status}
    else:
        est.setdefault(t.metodo, {})[t.chave] = dado
        coleta[t.chave] = {"em": agora_iso(), "status": status, "n": len(dado)}
    return status


def executar(client: PoliteClient, est: dict, t: Tarefa) -> str:
    org = (est.get("orgao") or {}).get(str(t.ano))
    return aplicar(est, t, buscar(client, est["municipio"]["tce"], org["codigo"] if org else None, t))


# ---------------------------------------------------------------------------- resumos
def resumo_exercicio(est: dict, ano: int, hoje: date) -> dict:
    coleta = est.get("coleta", {})
    bal = est.get("balancete", {})
    meses = []
    ultimo = 0
    for mes in range(1, 13):
        chave = ym(ano, mes)
        reg = coleta.get("balancete", {}).get(chave)
        linhas = bal.get(chave) or []
        tot = [sum(l[1 + i] for l in linhas) for i in range(6)]
        tem = bool(linhas) and any(tot)
        if tem:
            ultimo = mes
        meses.append(
            {
                "mes": mes,
                "consultado": bool(reg),
                "com_dados": tem,
                "empenhado": tot[0] - tot[1] if tem else None,
                "liquidado": tot[2] - tot[3] if tem else None,
                "pago": tot[4] - tot[5] if tem else None,
                # acumulado no ano até este mês, do próprio balancete: base para comparar Câmaras no mesmo corte
                "pago_acumulado": sum(l[11] - l[12] for l in linhas) if tem else None,
            }
        )
    out = {"ano": ano, "ultimo_mes": ultimo or None, "meses": meses}
    if not ultimo:
        return out
    # Acumulado do ano: vem do próprio balancete do último mês (não depende de ter todos os meses)
    linhas = bal[ym(ano, ultimo)]
    acc = lambda i: sum(l[7 + i] for l in linhas)  # noqa: E731
    out["acumulado"] = {
        "empenhado": acc(0) - acc(1),
        "liquidado": acc(2) - acc(3),
        "pago": acc(4) - acc(5),
    }
    cats: dict[str, int] = defaultdict(int)
    elementos = []
    for l in linhas:
        pago = l[11] - l[12]
        cats[categoria_elemento(l[0])] += pago
        elementos.append({"elemento": l[0], "categoria": categoria_elemento(l[0]), "pago": pago, "empenhado": l[7] - l[8]})
    out["categorias"] = {c: v for c, v in sorted(cats.items(), key=lambda kv: -kv[1]) if v}
    out["elementos"] = sorted([e for e in elementos if e["pago"] or e["empenhado"]], key=lambda e: -e["pago"])
    out["meses_consultados"] = sum(1 for m in meses if m["consultado"])
    return out


def credores_exercicio(est: dict, ano: int) -> dict:
    """Junta empenhos (credor) e pagamentos do exercício. Pagamento sem empenho conhecido fica à parte."""
    empenhos: dict[str, dict] = {}
    for chave, lista in (est.get("empenhos") or {}).items():
        if chave.startswith(str(ano)):
            for e in lista or []:
                empenhos[e["k"]] = {**e, "mes_ref": int(chave[4:])}
    pago_por_empenho: dict[str, int] = defaultdict(int)
    for chave, mapa in (est.get("pagamentos") or {}).items():
        if chave.startswith(str(ano)):
            for k, v in (mapa or {}).items():
                pago_por_empenho[k] += v
    sem_credor = sum(v for k, v in pago_por_empenho.items() if k not in empenhos)
    por_credor: dict[str, dict] = {}
    for k, e in empenhos.items():
        ck = e["doc"] or name_key(e["credor"])
        c = por_credor.setdefault(ck, {"credor": e["credor"], "doc": e["doc"], "tipo_doc": e["tipo_doc"],
                                       "empenhado": 0, "pago": 0, "empenhos": 0})
        c["empenhado"] += e["valor"]
        c["pago"] += pago_por_empenho.get(k, 0)
        c["empenhos"] += 1
    ranking = sorted(por_credor.values(), key=lambda c: (-c["pago"], -c["empenhado"]))
    cobertura = {
        "meses_empenhos": sum(1 for k in (est.get("coleta", {}).get("empenhos") or {}) if k.startswith(str(ano))),
        "meses_pagamentos": sum(1 for k in (est.get("coleta", {}).get("pagamentos") or {}) if k.startswith(str(ano))),
    }
    return {
        "top": ranking[:15],
        "total_credores": len(ranking),
        "pago_sem_empenho_identificado": sem_credor,
        "cobertura": cobertura,
    }


def montar_resumo(est: dict, hoje: date) -> dict:
    anos = {}
    for ano in exercicios(hoje):
        r = resumo_exercicio(est, ano, hoje)
        r["credores"] = credores_exercicio(est, ano)
        anos[str(ano)] = r
    # Variação frente ao mesmo período do ano anterior, só se o balancete daquele mês foi coletado
    atual, anterior = anos[str(hoje.year)], anos[str(hoje.year - 1)]
    var = None
    m = atual.get("ultimo_mes")
    if m:
        linhas_ant = (est.get("balancete") or {}).get(ym(hoje.year - 1, m))
        if linhas_ant:
            pago_ant = sum(l[11] - l[12] for l in linhas_ant)
            if pago_ant > 0:
                var = {
                    "periodo": f"jan–{MESES_CURTOS[m - 1]}" if m > 1 else "jan",
                    "pago_atual": atual["acumulado"]["pago"],
                    "pago_anterior": pago_ant,
                    "variacao": round((atual["acumulado"]["pago"] - pago_ant) / pago_ant, 4),
                }
    return {"anos": anos, "comparacao_ano_anterior": var}


# ---------------------------------------------------------------------------- municípios e índice
def carregar_municipios(client: PoliteClient, anterior: list[dict] | None) -> list[dict]:
    """Lista do TCE (código SIM ↔ IBGE) + população IBGE. Em caso de falha, reaproveita a lista anterior."""
    try:
        tce = _rows(client.get(f"{TCE}/municipios.json", expect="json").content)
        pop_raw = json.loads(client.get(IBGE_POP, expect="json", params={"localidades": "N6[N3[23]]"}).content)
    except FetchError as exc:
        if anterior:
            log.warning("Lista de municípios indisponível (%s); usando a anterior", exc)
            return anterior
        raise
    pops: dict[str, dict] = {}
    for s in pop_raw[0]["resultados"][0]["series"]:
        loc = s["localidade"]
        serie = {int(a): int(v) for a, v in s["serie"].items() if str(v).isdigit()}
        pops[loc["id"]] = {"nome": loc["nome"].rsplit(" - ", 1)[0], "serie": serie}
    out = []
    for r in tce:
        ibge = str(r.get("geoibgeId") or "").strip()
        p = pops.get(ibge)
        nome = p["nome"] if p else clean_text(r.get("nome_municipio")).title()
        ultimo_ano = max(p["serie"]) if p and p["serie"] else None
        out.append(
            {
                "ibge": ibge,
                "tce": str(r["codigo_municipio"]).strip(),
                "nome": nome,
                "slug": slugify(nome),
                "populacao": p["serie"][ultimo_ano] if ultimo_ano else None,
                "populacao_ano": ultimo_ano,
                "populacao_serie": {str(a): v for a, v in sorted((p or {}).get("serie", {}).items())},
            }
        )
    if len(out) < 150:  # o Ceará tem 184 municípios: lista curta = resposta suspeita
        if anterior:
            log.warning("Lista de municípios com só %d itens; usando a anterior", len(out))
            return anterior
        raise FetchError(f"Lista de municípios incompleta ({len(out)})")
    return sorted(out, key=lambda m: m["slug"])


def caminho_municipio(ibge: str, base: Path) -> Path:
    return base / "m" / f"{ibge}.json"


def carregar_estado(m: dict, base: Path) -> dict:
    est = load_json(caminho_municipio(m["ibge"], base)) or {}
    est["versao"] = VERSAO
    est["municipio"] = {k: m[k] for k in ("ibge", "tce", "nome", "slug", "populacao", "populacao_ano", "populacao_serie")}
    return est


def podar(est: dict, hoje: date) -> None:
    """Descarta exercícios fora da janela (na virada do ano, o mais antigo sai)."""
    validos = {str(a) for a in exercicios(hoje)}
    for secao in ("balancete", "empenhos", "pagamentos"):
        est[secao] = {k: v for k, v in (est.get(secao) or {}).items() if k[:4] in validos}
    for metodo, regs in (est.get("coleta") or {}).items():
        est["coleta"][metodo] = {k: v for k, v in regs.items() if k[:4] in validos}
    est["orgao"] = {k: v for k, v in (est.get("orgao") or {}).items() if k in validos}


def salvar_estado(est: dict, base: Path, hoje: date, *, forcar: bool = True) -> bool:
    """Grava o arquivo do município. Com forcar=False só grava se o resumo mudou (evita commits vazios)."""
    podar(est, hoje)
    for lista in (est.get("empenhos") or {}).values():
        for e in lista or []:  # categoria pela mesma regra auditável do balancete (etl/mappings.py)
            e["categoria"] = categoria_elemento(e.get("elemento", ""))
    novo = montar_resumo(est, hoje)
    if not forcar and novo == est.get("resumo"):
        return False
    est["resumo"] = novo
    est["atualizado_em"] = agora_iso()
    write_json_atomic(caminho_municipio(est["municipio"]["ibge"], base), est)
    return True


def entrada_indice(est: dict) -> dict:
    m = est["municipio"]
    r = est.get("resumo") or {}
    anos = {}
    for ano, a in (r.get("anos") or {}).items():
        acc = a.get("acumulado")
        anos[ano] = {
            "ultimo_mes": a.get("ultimo_mes"),
            "pago": acc["pago"] if acc else None,
            "empenhado": acc["empenhado"] if acc else None,
            "pago_mensal": [x["pago"] for x in a.get("meses", [])],
            "pago_acumulado": [x.get("pago_acumulado") for x in a.get("meses", [])],
            "categorias": a.get("categorias") or {},
            "top_credor": (a.get("credores", {}).get("top") or [None])[0],
        }
    coleta = est.get("coleta") or {}
    return {
        **{k: m[k] for k in ("ibge", "tce", "nome", "slug", "populacao", "populacao_ano")},
        "orgao": next((o for o in (est.get("orgao") or {}).values() if o), None),
        "anos": anos,
        "comparacao_ano_anterior": r.get("comparacao_ano_anterior"),
        "consultas": {k: len(v) for k, v in coleta.items()},
        "atualizado_em": est.get("atualizado_em"),
    }


def corte_comum(entradas: list[dict], ano: int) -> int | None:
    """Último mês que ao menos 80% das Câmaras com dados no ano já enviaram — base justa para comparar."""
    ultimos = sorted(e["anos"].get(str(ano), {}).get("ultimo_mes") or 0 for e in entradas)
    ultimos = [u for u in ultimos if u]
    if not ultimos:
        return None
    return ultimos[int(len(ultimos) * 0.2)] if len(ultimos) >= 5 else ultimos[0]


def montar_indice(municipios: list[dict], base: Path, hoje: date, execucao: dict, anterior: dict | None,
                  regiao: dict | None = None) -> dict:
    entradas = []
    antigos = {e["ibge"]: e for e in (anterior or {}).get("municipios", [])}
    for m in municipios:
        est = load_json(caminho_municipio(m["ibge"], base))
        if est and est.get("resumo"):
            entradas.append(entrada_indice(est))
        elif m["ibge"] in antigos:
            entradas.append(antigos[m["ibge"]])  # arquivo ilegível: mantém a entrada anterior
        else:
            entradas.append({**{k: m[k] for k in ("ibge", "tce", "nome", "slug", "populacao", "populacao_ano")},
                             "orgao": None, "anos": {}, "comparacao_ano_anterior": None, "consultas": {},
                             "atualizado_em": None})
    estados = {m["ibge"]: load_json(caminho_municipio(m["ibge"], base)) or {"coleta": {}} for m in municipios}
    total, em_dia = 0, 0
    for ibge, est in estados.items():
        for ano in exercicios(hoje):
            for metodo in ("balancete", "empenhos", "pagamentos"):
                for mes in meses_do_exercicio(ano, hoje):
                    total += 1
                    if (est.get("coleta", {}).get(metodo) or {}).get(ym(ano, mes)):
                        em_dia += 1
    return {
        "versao": VERSAO,
        "gerado_em": agora_iso(),
        "exercicios": exercicios(hoje),
        "corte_comum": {str(a): corte_comum(entradas, a) for a in exercicios(hoje)},
        "carga": {"consultas_previstas": total, "consultas_feitas": em_dia},
        "execucao": execucao,
        "regiao": regiao,
        "fontes": {
            "tce": "https://api.tce.ce.gov.br/index.php/doc",
            "metodos": [f"{TCE}/{x}.json" for x in ("municipios", "orgaos", "balancete_despesa_orcamentaria",
                                                      "notas_empenhos", "notas_pagamentos")],
            "ibge": IBGE_POP + "?localidades=N6[N3[23]]",
        },
        "municipios": entradas,
    }


# ---------------------------------------------------------------------------- orquestração
def coletar(client: PoliteClient, estados: dict[str, dict], base: Path, hoje: date, limite: float, execucao: dict,
            paralelo: int = 1) -> None:
    """Executa a fila até acabar o tempo. Replaneja quando a fila esvazia (o órgão recém-descoberto libera as
    consultas de despesa). A rede roda em threads; o estado só é alterado aqui, na thread principal."""
    tentadas: set[Tarefa] = set()
    falhas_seguidas = 0
    contador = 0
    with ThreadPoolExecutor(max_workers=max(1, paralelo)) as pool:
        while time.monotonic() < limite:
            fila = [t for t in planejar(estados, hoje) if t not in tentadas]
            if not fila:
                execucao["interrompida_por"] = "fila_concluida"
                return
            log.info("Fila: %d consultas pendentes", len(fila))
            pendentes: dict = {}
            it = iter(fila)
            esgotada = False
            while pendentes or not esgotada:
                while not esgotada and len(pendentes) < max(1, paralelo) and time.monotonic() < limite:
                    t = next(it, None)
                    if t is None:
                        esgotada = True
                        break
                    est = estados[t.ibge]
                    org = (est.get("orgao") or {}).get(str(t.ano))
                    if t.metodo != "orgao" and not org:
                        continue
                    tentadas.add(t)
                    fut = pool.submit(buscar, client, est["municipio"]["tce"], org["codigo"] if org else None, t)
                    pendentes[fut] = t
                if not pendentes:
                    break
                feitos, _ = wait(pendentes, return_when=FIRST_COMPLETED)
                for fut in feitos:
                    t = pendentes.pop(fut)
                    est = estados[t.ibge]
                    try:
                        aplicar(est, t, fut.result())
                        execucao["consultas"] += 1
                        falhas_seguidas = 0
                        salvar_estado(est, base, hoje)  # cada resposta já fica gravada: cancelamento não perde nada
                    except Exception as exc:  # noqa: BLE001 — uma resposta estranha nunca derruba a coleta inteira
                        execucao["falhas"] += 1
                        falhas_seguidas += 1
                        log.warning("%s %s %s: %s: %s", est["municipio"]["nome"], t.metodo, t.chave,
                                    type(exc).__name__, exc, exc_info=not isinstance(exc, FetchError))
                    contador += 1
                    if contador % 100 == 0:
                        log.info("%d consultas feitas (%d falhas)", execucao["consultas"], execucao["falhas"])
                if falhas_seguidas >= 8:
                    execucao["interrompida_por"] = "api_indisponivel"
                    log.error("API do TCE-CE falhou 8 vezes seguidas; encerrando e guardando o progresso")
                    for fut in pendentes:
                        fut.cancel()
                    return
                if time.monotonic() >= limite and not pendentes:
                    break
        execucao["interrompida_por"] = "orcamento_de_tempo"


def rodar(minutos: float, filtro: list[str] | None = None, so_indice: bool = False, base: Path | None = None,
          hoje: date | None = None, client: PoliteClient | None = None, paralelo: int = 1,
          regiao: frozenset[str] | None = REGIAO_IBGE) -> dict:
    """Coleta e recalcula o índice. ``regiao``: códigos IBGE do recorte (None = os 184 municípios)."""
    base = base or DIR
    hoje = hoje or date.today()
    inicio = time.monotonic()
    limite = inicio + minutos * 60
    indice_ant = load_json(base / "index.json")
    proprio = client is None
    # API lenta (2–18 s por resposta): até `paralelo` consultas em andamento, inícios espaçados >= 1 s (limite de 1 req/s)
    client = client or PoliteClient(min_interval=max(1.0, config.MIN_INTERVAL_TCE_S))
    execucao = {"inicio": agora_iso(), "orcamento_minutos": minutos, "consultas": 0, "falhas": 0,
                "interrompida_por": None}
    try:
        anteriores = [{**{k: e[k] for k in ("ibge", "tce", "nome", "slug", "populacao", "populacao_ano")},
                       "populacao_serie": {}} for e in (indice_ant or {}).get("municipios", [])]
        lista_salva = load_json(base / "municipios.json")
        if so_indice and lista_salva:
            municipios = lista_salva
        else:
            municipios = carregar_municipios(client, lista_salva or anteriores or None)
            write_json_atomic(base / "municipios.json", municipios)
        if regiao:
            municipios = [m for m in municipios if m["ibge"] in regiao]
        alvo = [m for m in municipios if not filtro or m["tce"] in filtro or m["ibge"] in filtro]
        estados = {m["ibge"]: carregar_estado(m, base) for m in alvo}

        if not so_indice:
            coletar(client, estados, base, hoje, limite, execucao, paralelo)
        # resumos recalculados para todos (regras de agregação podem ter mudado)
        for est in estados.values():
            if est.get("coleta"):
                salvar_estado(est, base, hoje, forcar=False)
        execucao["fim"] = agora_iso()
        execucao["requisicoes_http"] = client.requests_made
        recorte = {"nome": REGIAO_NOME, "fonte": REGIAO_FONTE} if regiao == REGIAO_IBGE else None
        indice = montar_indice(municipios, base, hoje, execucao, indice_ant, recorte)
        write_json_atomic(base / "index.json", indice)
        log.info("Índice: %d/%d consultas da carga feitas; %d municípios", indice["carga"]["consultas_feitas"],
                 indice["carga"]["consultas_previstas"], len(indice["municipios"]))
        return indice
    finally:
        if proprio:
            client.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Câmaras da Serra da Ibiapaba — coleta incremental na API do TCE-CE")
    ap.add_argument("--minutos", type=float, default=float(__import__("os").environ.get("OBS_CE_MINUTOS", "60")),
                    help="orçamento de tempo desta execução (padrão 60)")
    ap.add_argument("--municipios", nargs="*", help="códigos TCE ou IBGE para limitar a coleta")
    ap.add_argument("--so-indice", action="store_true", help="não consulta a API; só recalcula resumos e índice")
    ap.add_argument("--paralelo", type=int, default=int(__import__("os").environ.get("OBS_CE_PARALELO", "3")),
                    help="consultas simultâneas à API do TCE-CE (padrão 3; inícios sempre espaçados >= 1 s)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        rodar(args.minutos, args.municipios, args.so_indice, paralelo=args.paralelo)
    except FetchError as exc:
        # Nunca derruba o pipeline: o site continua com o último índice válido
        log.error("Coleta do Ceará não concluída: %s", exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
