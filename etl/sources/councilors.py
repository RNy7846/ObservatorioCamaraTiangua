"""Parlamentares: lista da legislatura atual, perfis, Mesa Diretora e diárias."""
from __future__ import annotations

import json
import logging
import re

from bs4 import BeautifulSoup

from .. import config
from ..councilor_aliases import AliasResolver
from ..http import FetchError, PoliteClient
from ..normalize import clean_text, name_key, parse_date, to_cents

log = logging.getLogger("etl.councilors")

_PERFIL_ID = re.compile(r"/parlamentares/(\d+)/perfil")


def parse_councilor_list(html: str, legislatura: str = config.LEGISLATURA_ATUAL) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    out: dict[int, dict] = {}
    for item in soup.select(f'div.parlamentar-item[data-filter-value="{legislatura}"]'):
        a = item.find("a", href=_PERFIL_ID)
        if not a:
            continue
        cid = int(_PERFIL_ID.search(a["href"]).group(1))
        img = item.find("img")
        h3 = item.find("h3")
        p = item.find("p")
        out[cid] = {
            "id": cid,
            "nome_parlamentar": clean_text(h3.get_text()) if h3 else "",
            "partido": clean_text(p.get_text()) if p else "",
            "foto": (img.get("src") or "").strip() if img else None,
            "url_perfil": config.URLS["perfil"].format(id=cid),
            "url_materias": config.URLS["materias_parlamentar"].format(id=cid),
        }
    return sorted(out.values(), key=lambda c: name_key(c["nome_parlamentar"]))


def parse_profile(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    info: dict = {}
    for p in soup.select("p.texto-negrito"):
        label = clean_text(p.get_text())
        val = p.find_next_sibling("p")
        if not val:
            continue
        v = clean_text(val.get_text())
        if label == "Nome Civil" and "nome_civil" not in info:
            info["nome_civil"] = v
        elif label == "Cargo" and "cargo" not in info:
            info["cargo"] = v
    mail = soup.select_one('a[href^="mailto:"]')
    if mail:
        info["email"] = mail["href"].replace("mailto:", "").strip()
    return info


def parse_mesa(html: str) -> dict[str, str]:
    """Mesa Diretora vigente: primeiro bloco da página (período atual)."""
    soup = BeautifulSoup(html, "lxml")
    main = soup.find("main") or soup
    text = main.get_text("|", strip=True)
    parts = [clean_text(x) for x in text.split("|") if clean_text(x)]
    cargos = {"Presidente", "Vice-Presidente", "Primeiro(a) Secretário(a)", "Segundo(a) Secretário(a)"}
    mesa: dict[str, str] = {}
    try:
        start = next(i for i, x in enumerate(parts) if "(Atual)" in x)
    except StopIteration:
        return mesa
    i = start + 1
    while i < len(parts) - 1:
        nome, cargo = parts[i], parts[i + 1]
        if cargo in cargos:
            k = name_key(nome)
            if k in mesa:  # repetiu → começou o bloco de outro período
                break
            mesa[k] = cargo
            i += 2
        else:
            i += 1
            if mesa:
                break
    return mesa


def fetch_councilors(client: PoliteClient) -> list[dict]:
    html = client.get(config.URLS["parlamentares"], expect="html").text
    councilors = parse_councilor_list(html)
    if len(councilors) < 9:
        raise ValueError(f"lista de parlamentares suspeita ({len(councilors)} encontrados)")
    try:
        mesa = parse_mesa(client.get(config.URLS["mesa"], expect="html").text)
    except FetchError as exc:
        log.warning("Mesa Diretora indisponível: %s", exc)
        mesa = {}
    for c in councilors:
        try:
            c.update(parse_profile(client.get(c["url_perfil"], expect="html").text))
        except FetchError as exc:
            log.warning("Perfil %s indisponível: %s", c["id"], exc)
        c["cargo_mesa"] = mesa.get(name_key(c["nome_parlamentar"]))
    log.info("Parlamentares da legislatura atual: %d", len(councilors))
    return councilors


# ---------------------------------------------------------------------------
CARGOS_VEREADOR = {
    "VEREADOR A", "PRESIDENTE", "VICE PRESIDENTE", "PRIMEIRO A SECRETARIO A", "SEGUNDO A SECRETARIO A",
}


def parse_diarias(rows: list[dict], resolver: AliasResolver) -> tuple[dict[int, list[dict]], list[str]]:
    """Atribui diárias a vereadores somente com match exato de nome civil e cargo de vereador/Mesa."""
    por_vereador: dict[int, list[dict]] = {}
    for r in rows:
        cargo = name_key(r.get("Cargo/Função"))
        if cargo not in CARGOS_VEREADOR:
            continue
        nome = clean_text(r.get("Beneficiário/Motivo"))
        cid = resolver.resolve(nome)
        if cid is None:
            continue
        try:
            cents = to_cents(r.get("Valor"))
        except ValueError:
            continue
        d = parse_date(r.get("Início do afastamento")) or parse_date(r.get("data"))
        por_vereador.setdefault(cid, []).append(
            {
                "data": d.isoformat() if d else None,
                "numero": clean_text(r.get("Número")),
                "destino": clean_text(r.get("Cidade de destino")),
                "quantidade": int(clean_text(r.get("Quantidade de diárias")) or 0),
                "valor": round(cents / 100, 2),
                "motivo": clean_text(r.get("Motivo do afastamento"))[:400],
            }
        )
    return por_vereador, resolver.log_unresolved("diárias")


def fetch_diarias(client: PoliteClient) -> list[dict]:
    resp = client.export(config.URLS["diarias_lista"], config.URLS["diarias_export"], "json")
    rows = json.loads(resp.content.decode("utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("exportação de diárias vazia")
    return rows
