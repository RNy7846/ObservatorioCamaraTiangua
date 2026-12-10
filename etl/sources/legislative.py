"""Coletânea de Leis (normas jurídicas) e Proposições (matérias legislativas)."""
from __future__ import annotations

import json
import logging
import re
from urllib.parse import urlencode

from .. import config, listing
from ..classify import classificar, sigla_tipo
from ..http import PoliteClient
from ..mappings import TIPO_NORMA, TIPOS_NORMA_LEGISLATIVA
from ..models import Law, Proposition
from ..normalize import clean_text, name_key, parse_date

log = logging.getLogger("etl.legislative")


def _num_sort(numero: str) -> tuple[int, str]:
    m = re.match(r"(\d+)(.*)", numero)
    return (int(m.group(1)), m.group(2)) if m else (0, numero)


def parse_laws(rows: list[dict], id_map: dict) -> list[dict]:
    out = []
    for r in rows:
        codigo = clean_text(r.get("Tipo"))
        if codigo not in TIPOS_NORMA_LEGISLATIVA:
            continue
        if clean_text(r.get("Esfera da Federação")) not in ("", "Municipal"):
            continue
        tipo = TIPO_NORMA.get(codigo, f"Tipo {codigo}")
        numero = listing.numero_norm(clean_text(r.get("Número")) or "0")
        ano = int(clean_text(r.get("Ano")) or 0)
        d = parse_date(r.get("Data"))
        ementa = clean_text(r.get("Ementa"))
        c = classificar(ementa, tipo)
        rid = id_map.get(listing.norma_key(tipo, numero, ano))
        url = (
            config.URLS["lei_detalhe"].format(id=rid)
            if rid
            else config.URLS["leis_lista"] + "?" + urlencode({"numero": numero, "ano": ano, "tipo": codigo})
        )
        out.append(
            Law(
                id=f"{codigo}-{numero}-{ano}",
                tipo=tipo,
                tipo_codigo=codigo,
                numero=numero,
                ano=ano,
                data=d.isoformat() if d else None,
                ementa=ementa,
                tipo_impacto=c["tipo_impacto"],
                motivo_classificacao=c["motivo"],
                tags=c["tags"],
                tema_principal=c["tema_principal"],
                url=url,
                url_tipo="detalhe" if rid else "consulta",
            ).model_dump()
        )
    out.sort(key=lambda x: (x["data"] or "", _num_sort(x["numero"])), reverse=True)
    return out


def fetch_laws(client: PoliteClient, anos: list[int]) -> list[dict]:
    rows: list[dict] = []
    for ano in anos:
        resp = client.export(config.URLS["leis_lista"] + f"?ano={ano}", config.URLS["leis_export"].format(ano=ano), "json")
        part = json.loads(resp.content.decode("utf-8"))
        log.info("Leis %d: %d normas", ano, len(part))
        rows.extend(part)
    if not rows:
        raise ValueError("exportação de leis vazia")
    cache = listing.load_cache("normas_ids")
    for ano in anos:
        flag = f"__completo_{ano}__"
        known = cache if cache.get(flag) else {}
        found, pages, completo = listing.crawl(
            client, config.URLS["leis_lista"], listing.parse_norma_row, known, params={"ano": ano}
        )
        cache.update(found)
        if completo:
            cache[flag] = True
        log.info("Normas %d: %d IDs novos/atualizados em %d páginas", ano, len(found), pages)
    listing.save_cache("normas_ids", cache)
    return parse_laws(rows, cache)


# ---------------------------------------------------------------------------
def parse_propositions(rows: list[dict], id_map: dict, autor_para_vereador: dict[str, int]) -> list[dict]:
    out = []
    seen = set()
    for r in rows:
        tipo = clean_text(r.get("Tipo"))
        numero = listing.numero_norm(clean_text(r.get("Número")) or "0")
        ano = int(clean_text(r.get("Ano")) or 0)
        key = listing.proposicao_key(tipo, numero, ano)
        if key in seen:
            continue
        seen.add(key)
        classif = clean_text(r.get("Tipo de classificação"))
        ementa = clean_text(r.get("Ementa"))
        c = classificar(ementa, tipo, classif)
        autor = clean_text(r.get("Autor principal"))
        d = parse_date(r.get("Data da apresentação"))
        rid = id_map.get(key)
        url = (
            config.URLS["materia_detalhe"].format(id=rid)
            if rid
            else config.URLS["proposicoes_lista"] + "?" + urlencode({"numero": numero, "ano": ano})
        )
        out.append(
            Proposition(
                id=key,
                tipo=tipo,
                sigla=sigla_tipo(tipo),
                classificacao=classif,
                numero=numero,
                ano=ano,
                data=d.isoformat() if d else None,
                autor=autor,
                vereador_id=autor_para_vereador.get(name_key(autor)),
                ementa=ementa,
                em_tramitacao=clean_text(r.get("Em tramitação?")).lower() == "true",
                tipo_impacto=c["tipo_impacto"],
                motivo_classificacao=c["motivo"],
                tags=c["tags"],
                tema_principal=c["tema_principal"],
                url=url,
                url_tipo="detalhe" if rid else "consulta",
            ).model_dump()
        )
    out.sort(key=lambda x: (x["data"] or "", _num_sort(x["numero"])), reverse=True)
    return out


def fetch_propositions(client: PoliteClient, autor_para_vereador: dict[str, int]) -> list[dict]:
    leg = config.LEGISLATURA_ATUAL
    lista = config.URLS["proposicoes_lista"] + f"?legislatura={leg}"
    resp = client.export(lista, config.URLS["proposicoes_export"].format(leg=leg), "json")
    rows = json.loads(resp.content.decode("utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("exportação de proposições vazia")
    cache = listing.load_cache("materias_ids")
    known = cache if cache.get("__completo__") else {}
    found, pages, completo = listing.crawl(
        client, config.URLS["proposicoes_lista"], listing.parse_proposicao_row, known, params={"legislatura": leg}
    )
    cache.update(found)
    if completo:
        cache["__completo__"] = True
    listing.save_cache("materias_ids", cache)
    log.info("Proposições: %d exportadas; %d IDs em cache (%d páginas lidas)", len(rows), len(cache) - 1, pages)
    return parse_propositions(rows, cache, autor_para_vereador)
