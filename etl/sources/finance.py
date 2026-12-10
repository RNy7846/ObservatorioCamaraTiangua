"""Despesas (empenhos/liquidações/pagamentos) e contratos."""
from __future__ import annotations

import csv
import io
import json
import logging
from datetime import date

from .. import config, listing
from ..http import PoliteClient
from ..mappings import categorizar_despesa
from ..models import Contract, Expense
from ..normalize import (
    MoneyParseError,
    clean_supplier_name,
    clean_text,
    format_documento,
    parse_date,
    to_cents,
)

log = logging.getLogger("etl.finance")

TABS = {"empenhos": "empenho", "liquidacoes": "liquidacao", "pagamentos": "pagamento"}
CREDOR_NAO_INFORMADO = "NÃO INFORMADO NA FONTE"


def parse_expenses_csv(text: str, etapa: str, url_fonte: str, ano_minimo: int = 0) -> tuple[list[dict], list[str]]:
    """Converte o CSV oficial em registros validados. Retorna (registros, avisos)."""
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    expected = {"Data", "Etapa", "Número", "Natureza/Elemento", "Credor", "CPF/CNPJ", "Objeto/Ementa", "Valor (R$)"}
    missing = expected - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"CSV de despesas sem colunas esperadas: {sorted(missing)}")
    out, warnings = [], []
    seen: dict[str, int] = {}
    for i, row in enumerate(reader, start=2):
        d = parse_date(row.get("Data")) or parse_date(row.get("Data de Publicação"))
        if not d:
            warnings.append(f"linha {i}: data inválida {row.get('Data')!r}")
            continue
        if d.year < ano_minimo:
            continue
        try:
            cents = to_cents(row["Valor (R$)"])
        except MoneyParseError as exc:
            warnings.append(f"linha {i}: valor inválido ({exc})")
            continue
        natureza = clean_text(row["Natureza/Elemento"])
        objeto = clean_text(row["Objeto/Ementa"])
        categoria, regra = categorizar_despesa(natureza, objeto)
        doc, doc_tipo = format_documento(row.get("CPF/CNPJ"))
        numero = clean_text(row["Número"])
        base_id = f"{etapa[:3]}-{d.year}-{numero}"
        seen[base_id] = seen.get(base_id, 0) + 1
        rec_id = base_id if seen[base_id] == 1 else f"{base_id}-{seen[base_id]}"
        code = natureza.split(" - ")[0].strip()
        out.append(
            Expense(
                id=rec_id,
                etapa=etapa,
                data=d.isoformat(),
                ano=d.year,
                mes=d.month,
                numero=numero,
                processo=clean_text(row.get("Processo Administrativo")),
                natureza=natureza,
                elemento=code if code[:1].isdigit() else "",
                credor=clean_supplier_name(row.get("Credor")) or CREDOR_NAO_INFORMADO,
                documento=doc,
                documento_tipo=doc_tipo,
                objeto=objeto,
                fonte_recurso=clean_text(row.get("Fonte de Recurso")),
                valor=round(cents / 100, 2),
                valor_centavos=cents,
                categoria=categoria,
                regra_categoria=regra,
                url_fonte=url_fonte,
            ).model_dump()
        )
    return out, warnings


def fetch_expenses(client: PoliteClient, ano_minimo: int) -> tuple[list[dict], list[str]]:
    allrecs, warnings = [], []
    for tab, etapa in TABS.items():
        url = config.URLS["despesas_export"].format(tab=tab)
        resp = client.get(url, expect="csv", referer=config.URLS["despesas_portal"])
        resp.encoding = "utf-8"
        recs, w = parse_expenses_csv(resp.text, etapa, url, ano_minimo)
        if not recs:
            raise ValueError(f"exportação de {tab} veio sem registros")
        log.info("Despesas %s: %d registros (>= %d)", tab, len(recs), ano_minimo)
        allrecs.extend(recs)
        warnings.extend(f"{tab}: {x}" for x in w)
    allrecs.sort(key=lambda r: (r["data"], r["id"]), reverse=True)
    return allrecs, warnings


# ---------------------------------------------------------------------------
def parse_contracts(rows: list[dict], id_map: dict, hoje: date, ano_minimo: int) -> list[dict]:
    out = []
    for r in rows:
        numero = clean_text(r.get("Número"))
        d = parse_date(r.get("Data do contrato"))
        ini = parse_date(r.get("Início da vigência"))
        fim = parse_date(r.get("Fim da vigência"))
        vigente = bool(fim and fim >= hoje and (not ini or ini <= hoje))
        if not vigente and d and d.year < ano_minimo:
            continue
        doc, doc_tipo = format_documento(r.get("Documento do contratado"))
        rid = id_map.get(numero)
        url = (
            config.URLS["contrato_detalhe"].format(id=rid)
            if rid
            else config.URLS["contratos_lista"] + f"?numero={numero}"
        )
        out.append(
            Contract(
                id=numero,
                numero=numero,
                data=d.isoformat() if d else None,
                ano=d.year if d else None,
                vigencia_inicio=ini.isoformat() if ini else None,
                vigencia_fim=fim.isoformat() if fim else None,
                vigente=vigente,
                fornecedor=clean_supplier_name(r.get("Nome do contratado")) or CREDOR_NAO_INFORMADO,
                documento=doc,
                documento_tipo=doc_tipo,
                objeto=clean_text(r.get("Objeto")),
                modalidade=clean_text(r.get("Modalidade da licitação")),
                licitacao=clean_text(r.get("Nº da licitação")),
                processo=clean_text(r.get("Nº do processo administrativo")),
                aditivos=int(clean_text(r.get("Quantidade de aditivos")) or 0),
                valor_original=round(to_cents(r.get("Valor original") or "0") / 100, 2),
                valor_atualizado=round(to_cents(r.get("Valor atualizado") or r.get("Valor original") or "0") / 100, 2),
                url=url,
                url_tipo="detalhe" if rid else "consulta",
            ).model_dump()
        )
    out.sort(key=lambda c: (c["data"] or ""), reverse=True)
    return out


def fetch_contracts(client: PoliteClient, hoje: date, ano_minimo: int) -> list[dict]:
    resp = client.export(config.URLS["contratos_lista"], config.URLS["contratos_export"], "json")
    rows = json.loads(resp.content.decode("utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("exportação de contratos vazia")
    cache = listing.load_cache("contratos_ids")
    known = cache if cache.get("__completo__") else {}
    found, pages, completo = listing.crawl(
        client, config.URLS["contratos_lista"], listing.parse_contrato_row, known
    )
    cache.update(found)
    if completo:
        cache["__completo__"] = True
    listing.save_cache("contratos_ids", cache)
    log.info("Contratos: %d na exportação; %d IDs mapeados (%d páginas lidas)", len(rows), len(cache) - 1, pages)
    return parse_contracts(rows, cache, hoje, ano_minimo)
