"""Compras com preço fora do padrão — Câmaras da Serra da Ibiapaba.

Uso:  python -m etl.precos --minutos 20      (coleta incremental dos itens de nota fiscal + análise)
      python -m etl.precos --so-analise      (refaz a análise com o que já está no cache, sem consultar a API)

De onde vem
-----------
Cada despesa liquidada é comprovada por nota fiscal, e o SIM do TCE-CE publica **cada item** dessas notas
(``itens_notas_fiscais``): descrição, unidade, quantidade e valor unitário. Baixamos os itens de **todos os órgãos**
dos 9 municípios da região (Câmara, Prefeitura, fundos, secretarias): as Prefeituras compram os mesmos produtos em
volume (café, papel, material de limpeza, peças), o que dá uma referência de preço local e da mesma época.

O que é sinalizado (regra fixa, sem pontuação subjetiva)
--------------------------------------------------------
1. **Preço muito acima do habitual:** item de mercadoria comprado pela Câmara cujo valor unitário é pelo menos
   ``RAZAO_MINIMA`` vezes a mediana do mesmo item (mesma descrição normalizada e mesma unidade) em pelo menos
   ``NOTAS_MINIMAS`` notas fiscais de **outros órgãos** da região (outras Câmaras, Prefeituras, fundos), e cuja
   diferença paga a mais soma ao menos ``EXCESSO_MINIMO``. As compras da própria Câmara não entram na referência.
2. **Maiores preços unitários:** os itens mais caros comprados pela Câmara, com a referência quando existe. Um item
   caro sem compra comparável (o "brinquedo de R$ 20 mil") não tem mediana, mas aparece no topo desta lista.

Nada disso é acusação: embalagens diferentes com a mesma descrição, marca, frete ou urgência explicam muitas
diferenças. É um ponto de partida para conferir a nota, e cada achado traz as compras usadas na comparação.

Regras de coleta: 1 requisição por vez, intervalo mínimo por host e User-Agent identificável (``PoliteClient``);
consulta por município e mês de liquidação (a resposta do município inteiro no ano pode passar do limite da API);
falha nunca apaga o mês já baixado; o arquivo publicado só é trocado se a nova análise tiver dados.
"""
from __future__ import annotations

import argparse
import calendar
import gzip
import json
import logging
import re
import statistics
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

from . import config
from .ceara import (
    DIR as DIR_CE,
    PRIORITARIOS,
    REGIAO_IBGE,
    REGIAO_NOME,
    TCE,
    _rows,
    agora_iso,
    chave_empenho,
    exercicios,
    meses_do_exercicio,
    vencida,
    ym,
)
from .http import FetchError, PoliteClient
from .storage import load_json, write_json_atomic

log = logging.getLogger("etl.precos")

CACHE = config.CACHE_DIR / "precos"
SAIDA = DIR_CE / "precos.json"
VERSAO = 1

RAZAO_MINIMA = 2.0          # preço unitário >= 2x a mediana do mesmo item comprado por outros órgãos
NOTAS_MINIMAS = 3           # a mediana precisa de pelo menos 3 notas fiscais de outros órgãos
EXCESSO_MINIMO = 100_00     # e a diferença paga a mais precisa somar ao menos R$ 100 (centavos)
MAIORES = 15                # quantos itens na lista de maiores preços unitários
EXEMPLOS = 6                # quantas compras de referência mostrar em cada achado

_PALAVRAS_VAZIAS = set("DE DA DO DAS DOS COM PARA P C E EM A O AS OS NA NO NAS NOS TIPO MARCA REF MOD MODELO".split())
_UNIDADES = {
    "UNIDADE": "UN", "UNIDADES": "UN", "UND": "UN", "UN": "UN", "UNID": "UN", "UNI": "UN", "PECA": "UN", "PC": "UN",
    "PACOTE": "PCT", "PCT": "PCT", "PACOTES": "PCT", "CAIXA": "CX", "CX": "CX", "QUILO": "KG", "KG": "KG",
    "QUILOGRAMA": "KG", "LITRO": "L", "LT": "L", "L": "L", "LITROS": "L", "METRO": "M", "MT": "M", "M": "M",
}


# ---------------------------------------------------------------------------- normalização (pura, testável)
def sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def chave_item(descricao: str) -> str:
    """Descrição comparável: maiúsculas, sem acento e pontuação, sem palavras vazias. Números e códigos de modelo
    ficam (toner "1602" não se mistura com toner "1060")."""
    t = sem_acento((descricao or "").upper())
    return " ".join(w for w in re.split(r"[^A-Z0-9]+", t) if w and w not in _PALAVRAS_VAZIAS)


def unidade(u: str) -> str:
    t = sem_acento((u or "").strip().upper())
    return _UNIDADES.get(t, t)


def _centavos(texto) -> int | None:
    try:
        v = round(float(str(texto).strip()) * 100)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _numero(texto) -> float | None:
    try:
        v = float(str(texto).strip())
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def parse_itens(payload) -> list[list]:
    """Itens de mercadoria (tipo "M") de uma resposta de ``itens_notas_fiscais``, compactados em listas:
    [orgao, nota_fiscal, data_emissao_empenho, numero_empenho, data_liquidacao, descricao, unidade, quantidade,
    valor_unitario_centavos]. Serviços ("S") ficam de fora: "MÊS", "SERVIÇO" e afins não têm preço comparável."""
    out = []
    for r in _rows(payload):
        if (r.get("tipo_nota_fiscal") or "").strip().upper() != "M":
            continue
        q, vu = _numero(r.get("numero_quantidade_comprada")), _centavos(r.get("valor_unitario_item"))
        if q is None or vu is None:
            continue
        desc = " ".join(f"{r.get('descricao1_item') or ''} {r.get('descricao2_item') or ''}".split())
        if not desc:
            continue
        out.append([
            (r.get("codigo_orgao") or "").strip(),
            (r.get("numero_nota_fiscal") or "").strip(),
            (r.get("data_emissao") or "")[:10],
            (r.get("numero_nota_empenho") or "").strip(),
            (r.get("data_liquidacao") or "")[:10],
            desc[:200],
            (r.get("unidade_compra") or "").strip(),
            q,
            vu,
        ])
    return out


# ---------------------------------------------------------------------------- cache e fila
def caminho_mes(cache: Path, tce: str, chave: str) -> Path:
    return cache / f"{tce}_{chave}.json.gz"


def ler_mes(cache: Path, tce: str, chave: str) -> list[list] | None:
    p = caminho_mes(cache, tce, chave)
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        log.warning("Cache ilegível: %s", p)
        return None


def gravar_mes(cache: Path, tce: str, chave: str, itens: list[list]) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    p = caminho_mes(cache, tce, chave)
    tmp = p.with_suffix(".tmp")
    # mtime=0: o mesmo conteúdo gera o mesmo arquivo (sem commit à toa)
    with open(tmp, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz:
        gz.write(json.dumps(itens, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    tmp.replace(p)


def planejar(municipios: list[dict], estado: dict, hoje: date) -> list[tuple[str, int, int]]:
    """(tce, ano, mês) a consultar: nunca consultado antes de rechecagem; Tianguá primeiro; mês recente primeiro;
    rodízio entre municípios. Rechecagem pelas mesmas regras da coleta do Ceará (``ceara.vencida``)."""
    pend = []
    for ordem, m in enumerate(sorted(municipios, key=lambda m: m["ibge"])):
        vez = 0 if m["ibge"] in PRIORITARIOS else 1
        reg_mun = estado.get(m["tce"], {})
        for idx_ano, ano in enumerate(exercicios(hoje)):
            for mes in meses_do_exercicio(ano, hoje):
                reg = reg_mun.get(ym(ano, mes))
                if vencida(reg, ano, mes, hoje):
                    pend.append(((reg is not None), vez, idx_ano, -mes, ordem, (m["tce"], ano, mes)))
    pend.sort(key=lambda t: t[:5])
    return [t[-1] for t in pend]


def buscar_mes(client: PoliteClient, tce: str, ano: int, mes: int) -> list[list]:
    fim = calendar.monthrange(ano, mes)[1]
    resp = client.get(f"{TCE}/itens_notas_fiscais.json", expect="json", params={
        "codigo_municipio": tce,
        "exercicio_orcamento": f"{ano}00",
        "data_liquidacao": f"{ano}{mes:02d}01_{ano}{mes:02d}{fim:02d}",
    })
    return parse_itens(resp.content)


def coletar(client: PoliteClient, municipios: list[dict], cache: Path, hoje: date, limite: float,
            execucao: dict) -> None:
    estado_p = cache / "estado.json"
    estado = load_json(estado_p) or {}
    fila = planejar(municipios, estado, hoje)
    log.info("Itens de nota fiscal: %d consultas pendentes", len(fila))
    falhas_seguidas = 0
    for tce, ano, mes in fila:
        if time.monotonic() >= limite:
            execucao["interrompida_por"] = "orcamento_de_tempo"
            return
        chave = ym(ano, mes)
        try:
            itens = buscar_mes(client, tce, ano, mes)
        except Exception as exc:  # noqa: BLE001 — uma resposta estranha não derruba a coleta; o mês fica como estava
            execucao["falhas"] += 1
            falhas_seguidas += 1
            log.warning("itens_notas_fiscais %s %s: %s: %s", tce, chave, type(exc).__name__, exc)
            if falhas_seguidas >= 8:
                execucao["interrompida_por"] = "api_indisponivel"
                log.error("API do TCE-CE falhou 8 vezes seguidas; encerrando e guardando o progresso")
                return
            continue
        falhas_seguidas = 0
        execucao["consultas"] += 1
        gravar_mes(cache, tce, chave, itens)
        estado.setdefault(tce, {})[chave] = {"em": agora_iso(), "status": "ok" if itens else "vazio", "n": len(itens)}
        write_json_atomic(estado_p, estado)
    execucao["interrompida_por"] = "fila_concluida"


# ---------------------------------------------------------------------------- análise (pura, testável)
def _orgaos_camara(est: dict | None) -> dict[int, str]:
    """Código do órgão "Câmara Municipal" por exercício (descoberto pela coleta do Ceará; padrão "01")."""
    out = {}
    for ano, org in ((est or {}).get("orgao") or {}).items():
        if org and org.get("codigo"):
            out[int(ano)] = org["codigo"]
    return out


def _credores(est: dict | None) -> dict[str, dict]:
    """Credor de cada empenho da Câmara (nome e documento já mascarado pela coleta do Ceará)."""
    out = {}
    for lista in ((est or {}).get("empenhos") or {}).values():
        for e in lista or []:
            out[e["k"]] = {"credor": e.get("credor"), "doc": e.get("doc")}
    return out


def analisar(municipios: list[dict], itens_por_mun: dict[str, list[list]], estados: dict[str, dict | None],
             hoje: date) -> dict:
    """Compara cada item comprado pelas Câmaras com o mesmo item nas outras notas fiscais da região."""
    nomes = {m["tce"]: m for m in municipios}
    grupos: dict[tuple[str, str], list[dict]] = defaultdict(list)
    da_camara: list[dict] = []
    for tce, itens in itens_por_mun.items():
        m = nomes[tce]
        org_camara = _orgaos_camara(estados.get(m["ibge"]))
        for orgao, nf, emissao, empenho, liquidacao, desc, und, q, vu in itens:
            ano = int(liquidacao[:4]) if liquidacao[:4].isdigit() else None
            camara = orgao == org_camara.get(ano, "01")
            item = {"tce": tce, "orgao": orgao, "camara": camara, "nf": nf, "emissao": emissao, "empenho": empenho,
                    "data": liquidacao, "descricao": desc, "unidade": unidade(und), "unidade_original": und,
                    "quantidade": q, "valor_unitario": vu}
            chave = (chave_item(desc), item["unidade"])
            if chave[0]:
                grupos[chave].append(item)
            if camara:
                item["chave"] = chave
                da_camara.append(item)

    por_camara: dict[str, dict] = {}
    for m in municipios:
        por_camara[m["ibge"]] = {"ibge": m["ibge"], "tce": m["tce"], "nome": m["nome"], "slug": m["slug"], "itens": 0,
                                 "itens_com_referencia": 0, "achados": [], "maiores_precos": []}
    credores = {m["ibge"]: _credores(estados.get(m["ibge"])) for m in municipios}

    for item in da_camara:
        m = nomes[item["tce"]]
        saida = por_camara[m["ibge"]]
        saida["itens"] += 1
        # referência: o que os OUTROS órgãos pagaram (outras Câmaras e Prefeituras). As compras da própria Câmara
        # ficam de fora: se ela compra sempre caro, as próprias notas puxariam a mediana e esconderiam a diferença.
        refs = [r for r in grupos.get(item["chave"], []) if not (r["tce"] == item["tce"] and r["camara"])]
        notas = {(r["tce"], r["nf"]) for r in refs}
        ref = None
        if len(notas) >= NOTAS_MINIMAS:
            saida["itens_com_referencia"] += 1
            mediana = round(statistics.median(r["valor_unitario"] for r in refs))
            exemplos = sorted(refs, key=lambda r: r["data"], reverse=True)[:EXEMPLOS]
            ref = {
                "mediana": mediana,
                "minimo": min(r["valor_unitario"] for r in refs),
                "maximo": max(r["valor_unitario"] for r in refs),
                "notas": len(notas),
                "municipios": len({r["tce"] for r in refs}),
                "exemplos": [{"municipio": nomes[r["tce"]]["nome"], "orgao": "Câmara" if r["camara"] else "outro órgão",
                              "data": r["data"], "descricao": r["descricao"], "unidade": r["unidade_original"],
                              "valor_unitario": r["valor_unitario"]} for r in exemplos],
            }
        cred = credores[m["ibge"]].get(chave_empenho(item["emissao"], item["empenho"])) or {}
        registro = {
            "data": item["data"],
            "descricao": item["descricao"],
            "unidade": item["unidade_original"],
            "quantidade": item["quantidade"],
            "valor_unitario": item["valor_unitario"],
            "total": round(item["valor_unitario"] * item["quantidade"]),
            "nota_fiscal": item["nf"],
            "empenho": item["empenho"],
            "data_empenho": item["emissao"],
            "credor": cred.get("credor"),
            "doc": cred.get("doc"),
            "referencia": ref,
        }
        if ref:
            razao = item["valor_unitario"] / ref["mediana"] if ref["mediana"] else None
            excesso = round((item["valor_unitario"] - ref["mediana"]) * item["quantidade"])
            if razao and razao >= RAZAO_MINIMA and excesso >= EXCESSO_MINIMO:
                saida["achados"].append({**registro, "razao": round(razao, 2), "excesso": excesso})
        saida["maiores_precos"].append(registro)

    for saida in por_camara.values():
        saida["achados"].sort(key=lambda a: -a["excesso"])
        maiores = sorted(saida["maiores_precos"], key=lambda r: -r["valor_unitario"])
        # o mesmo produto repetido em várias notas aparece uma vez (a compra mais cara)
        vistos, unicos = set(), []
        for r in maiores:
            k = (chave_item(r["descricao"]), r["valor_unitario"])
            if k not in vistos:
                vistos.add(k)
                unicos.append(r)
        saida["maiores_precos"] = unicos[:MAIORES]

    datas = sorted(i["data"] for i in da_camara if i["data"])
    return {
        "versao": VERSAO,
        "gerado_em": agora_iso(),
        "regiao": REGIAO_NOME,
        "periodo": {"de": datas[0] if datas else None, "ate": datas[-1] if datas else None},
        "criterio": {"razao_minima": RAZAO_MINIMA, "notas_minimas": NOTAS_MINIMAS, "excesso_minimo": EXCESSO_MINIMO},
        "base": {"itens_regiao": sum(len(v) for v in grupos.values()), "itens_camaras": len(da_camara),
                 "municipios_com_dados": sorted(nomes[t]["nome"] for t, v in itens_por_mun.items() if v)},
        "fonte": f"{TCE}/itens_notas_fiscais.json",
        "camaras": por_camara,
    }


# ---------------------------------------------------------------------------- orquestração
def carregar_municipios_regiao(base_ce: Path) -> list[dict]:
    lista = load_json(base_ce / "municipios.json") or []
    return [m for m in lista if m["ibge"] in REGIAO_IBGE]


def ler_cache(municipios: list[dict], cache: Path, hoje: date) -> dict[str, list[list]]:
    out: dict[str, list[list]] = {}
    for m in municipios:
        itens: list[list] = []
        for ano in exercicios(hoje):
            for mes in meses_do_exercicio(ano, hoje):
                itens.extend(ler_mes(cache, m["tce"], ym(ano, mes)) or [])
        out[m["tce"]] = itens
    return out


def rodar(minutos: float, so_analise: bool = False, base_ce: Path | None = None, cache: Path | None = None,
          hoje: date | None = None, client: PoliteClient | None = None) -> dict | None:
    base_ce = base_ce or DIR_CE
    cache = cache or CACHE
    hoje = hoje or date.today()
    limite = time.monotonic() + minutos * 60
    proprio = client is None
    client = client or PoliteClient(min_interval=max(1.0, config.MIN_INTERVAL_TCE_S))
    execucao = {"inicio": agora_iso(), "consultas": 0, "falhas": 0, "interrompida_por": None}
    try:
        municipios = carregar_municipios_regiao(base_ce)
        if not municipios:
            log.error("Lista de municípios indisponível (rode etl.ceara antes); nada a fazer")
            return None
        if not so_analise:
            coletar(client, municipios, cache, hoje, limite, execucao)
        estados = {m["ibge"]: load_json(base_ce / "m" / f"{m['ibge']}.json") for m in municipios}
        resultado = analisar(municipios, ler_cache(municipios, cache, hoje), estados, hoje)
        resultado["execucao"] = {**execucao, "fim": agora_iso()}
        if not resultado["base"]["itens_camaras"]:
            log.warning("Nenhum item das Câmaras no cache: o arquivo publicado anterior fica como está")
            return resultado
        write_json_atomic(base_ce / "precos.json", resultado)
        n = sum(len(c["achados"]) for c in resultado["camaras"].values())
        log.info("Preços: %d itens das Câmaras, %d sinalizados", resultado["base"]["itens_camaras"], n)
        return resultado
    finally:
        if proprio:
            client.close()


def main(argv: list[str] | None = None) -> int:
    import os

    ap = argparse.ArgumentParser(description="Compras com preço fora do padrão — Câmaras da Serra da Ibiapaba")
    ap.add_argument("--minutos", type=float, default=float(os.environ.get("OBS_PRECOS_MINUTOS", "20")),
                    help="orçamento de tempo da coleta (padrão 20)")
    ap.add_argument("--so-analise", action="store_true", help="não consulta a API; só refaz a análise do cache")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        rodar(args.minutos, args.so_analise)
    except FetchError as exc:
        log.error("Análise de preços não concluída: %s", exc)  # nunca derruba o pipeline
    return 0


if __name__ == "__main__":
    sys.exit(main())
