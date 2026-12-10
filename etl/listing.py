"""Raspagem incremental das listagens HTML paginadas para obter IDs internos.

As exportações oficiais não trazem o ID usado nas URLs de detalhe. As listagens
HTML trazem, mas só 7–10 itens por página. Mantemos um cache (etl/cache/*.json)
e, a cada execução, percorremos apenas as páginas iniciais até encontrar uma
página inteira de itens já conhecidos.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Callable, Iterable

from bs4 import BeautifulSoup

from . import config
from .http import FetchError, PoliteClient
from .normalize import clean_text, name_key

log = logging.getLogger("etl.listing")

_NUM_ANO = re.compile(r"N[ºo°]\s*(\d+[A-Za-z]?)\s*/\s*(\d{4})")
_ID_IN = re.compile(r"/(\d+)/(?:detalhe|resumo)/?\s*$")


def cache_path(name: str) -> Path:
    return config.CACHE_DIR / f"{name}.json"


def load_cache(name: str) -> dict:
    try:
        with open(cache_path(name), encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_cache(name: str, data: dict) -> None:
    p = cache_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=0, sort_keys=True)
        f.write("\n")


def _cells(tr) -> dict[str, str]:
    out = {}
    for td in tr.find_all("td"):
        label = clean_text(td.get("data-label") or "")
        out[label] = td
    return out


def _row_id(tr) -> str | None:
    for a in tr.find_all("a", href=True):
        m = _ID_IN.search(a["href"].strip())
        if m:
            return m.group(1)
    return None


# --- parsers de linha -------------------------------------------------------
def parse_proposicao_row(tr) -> tuple[str, str] | None:
    c = _cells(tr)
    num = c.get("Número / Data")
    tipo = c.get("Tipo")
    rid = _row_id(tr)
    if not (num and tipo and rid):
        return None
    m = _NUM_ANO.search(num.get_text(" ", strip=True))
    if not m:
        return None
    return proposicao_key(tipo.get_text(" ", strip=True), m.group(1), m.group(2)), rid


def numero_norm(numero) -> str:
    """'033' → '33'; '4A' → '4A' (a Câmara publica números com sufixo)."""
    s = str(numero).strip().upper()
    return re.sub(r"^0+(?=\d)", "", s)


def proposicao_key(tipo: str, numero, ano) -> str:
    return f"{name_key(tipo)}|{numero_norm(numero)}|{ano}"


def parse_norma_row(tr) -> tuple[str, str] | None:
    c = _cells(tr)
    num = c.get("Número / Data")
    te = c.get("Tipo / Ementa")
    rid = _row_id(tr)
    if not (num and te and rid):
        return None
    m = _NUM_ANO.search(num.get_text(" ", strip=True))
    if not m:
        return None
    tipo = te.get_text("|", strip=True).split("|")[0]
    return norma_key(tipo, m.group(1), m.group(2)), rid


def norma_key(tipo: str, numero, ano) -> str:
    return f"{name_key(tipo)}|{numero_norm(numero)}|{ano}"


def parse_contrato_row(tr) -> tuple[str, str] | None:
    c = _cells(tr)
    td = c.get("Contrato")
    rid = _row_id(tr)
    if not (td and rid):
        return None
    numero = td.get_text("|", strip=True).split("|")[0].strip()
    return numero, rid


def parse_sessao_row(tr) -> tuple[str, dict] | None:
    c = _cells(tr)
    rid = _row_id(tr)
    if not rid or "Sessão" not in c:
        return None
    abertura = c["Abertura"].get_text("|", strip=True).split("|") if "Abertura" in c else []
    data_br = abertura[0] if abertura else ""
    hora = abertura[1] if len(abertura) > 1 else ""
    d = ""
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", data_br)
    if m:
        d = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return rid, {
        "id": int(rid),
        "titulo": clean_text(c["Sessão"].get_text(" ", strip=True)),
        "data": d,
        "hora": hora.strip(),
        "status": clean_text(c["Status"].get_text(" ", strip=True)) if "Status" in c else "",
        "tipo_portal": clean_text(c["Tipo"].get_text(" ", strip=True)) if "Tipo" in c else "",
    }


def iter_rows(html: str) -> Iterable:
    soup = BeautifulSoup(html, "lxml")
    for tr in soup.select("table tbody tr"):
        yield tr


def has_next(html: str, page: int) -> bool:
    return f"page={page + 1}" in html


def crawl(
    client: PoliteClient,
    base_url: str,
    row_parser: Callable,
    known: dict,
    *,
    params: dict | None = None,
    max_pages: int = config.MAX_PAGINAS_LISTAGEM,
    stop_after_known_pages: int = 1,
    stop: Callable[[dict], bool] | None = None,
) -> tuple[dict, int, bool]:
    """Percorre páginas e devolve (novos_itens, páginas_lidas, completo?).

    Para quando: não há próxima página; ``stop_after_known_pages`` páginas
    consecutivas sem nenhum item novo; ``stop(item_value)`` retorna True; ou
    ``max_pages`` atingido (``completo=False``).
    """
    found: dict = {}
    known_streak = 0
    page = 1
    while page <= max_pages:
        q = dict(params or {})
        if page > 1:
            q["page"] = page
        try:
            resp = client.get(base_url, expect="html", params=q)
        except FetchError as exc:
            log.warning("Listagem interrompida em %s página %d: %s", base_url, page, exc)
            return found, page - 1, False
        html = resp.text
        new_here = 0
        stop_now = False
        for tr in iter_rows(html):
            parsed = row_parser(tr)
            if not parsed:
                continue
            k, v = parsed
            if k not in known and k not in found:
                new_here += 1
            found[k] = v
            if stop and stop(v):
                stop_now = True
        if stop_now or not has_next(html, page):
            return found, page, True
        known_streak = known_streak + 1 if new_here == 0 else 0
        if known and known_streak >= stop_after_known_pages:
            return found, page, True
        page += 1
    return found, max_pages, False
