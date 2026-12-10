"""Sessões plenárias, presença e votações — com rastreabilidade documental.

Regras contra falso positivo (ver docs/data_sources.md §7):

* Presença vem do painel eletrônico oficial (``status_leitura = "estruturado"``).
  Sem painel, usa-se a ata em PDF com camada de texto (``pdf_texto``): quem é
  citado como presente vira ``presente``; quem não é citado vira ``nao_consta``
  — NUNCA ausente. Ata escaneada sem texto ou não publicada → sessão
  ``sem_dados_verificaveis`` (fora do denominador da taxa de presença).
* Votos individuais só de votação nominal explícita (``nominal_explicita``) ou,
  em votação simbólica, quando a ata diz literalmente "por unanimidade" E a
  lista de presentes está verificada (``unanimidade_em_ata``). Expressões como
  "aprovado por maioria" nunca geram votos individuais.
"""
from __future__ import annotations

import io
import logging
import re
from datetime import date, timedelta

from bs4 import BeautifulSoup

from . import config, listing
from .councilor_aliases import AliasResolver
from .http import FetchError, PoliteClient
from .normalize import clean_text, name_key, strip_accents

log = logging.getLogger("etl.sessions")

TRECHO_MAX = 280

ESTADOS_PRESENCA = ("presente", "ausencia_justificada", "ausencia_nao_justificada", "nao_consta")
VOTO_MAP = {
    "SIM": "sim",
    "NAO": "nao",
    "ABSTENCAO": "abstencao",
    "AUSENTE": "ausente",
    "NAO VOTOU": "nao_votou",
}


def _trecho(texto: str) -> str:
    t = clean_text(texto)
    return t if len(t) <= TRECHO_MAX else t[: TRECHO_MAX - 1].rstrip() + "…"


def tipo_sessao(titulo: str, tipo_portal: str = "") -> str:
    t = name_key(f"{titulo} {tipo_portal}")
    if "SOLENE" in t:
        return "solene"
    if "EXTRAORDINARIA" in t:
        return "extraordinaria"
    return "ordinaria"


# ---------------------------------------------------------------------------
# Presença (painel)
# ---------------------------------------------------------------------------
def parse_presence(html: str, url: str) -> list[dict] | None:
    """Lê a tabela de presença do painel. Retorna None se não houver dados estruturados."""
    soup = BeautifulSoup(html, "lxml")
    out = []
    for tr in soup.select("table tbody tr"):
        tds = tr.find_all("td")
        cell = next((td for td in tds if (td.get("data-label") or "").strip() == "Presença"), None)
        nome_td = next((td for td in tds if (td.get("data-label") or "").strip() == "Parlamentar"), None)
        if cell is None or nome_td is None:
            continue
        nome = clean_text(nome_td.get_text(" ", strip=True))
        partido_td = next((td for td in tds if (td.get("data-label") or "").strip() == "Partido"), None)
        partido = clean_text(partido_td.get_text(" ", strip=True)) if partido_td else ""
        icon = cell.find("i")
        classes = " ".join(icon.get("class", [])) if icon else ""
        texto = clean_text(cell.get_text(" ", strip=True))
        motivo = None
        if "fa-circle-check" in classes:
            estado = "presente"
        elif "fa-user-xmark" in classes:
            if name_key(texto) in ("SEM JUSTIFICATIVA", ""):
                estado = "ausencia_nao_justificada"
            else:
                estado = "ausencia_justificada"
                motivo = texto
        else:
            # "Afastado" (licença) ou ícone desconhecido: não se afirma presença nem falta
            estado = "nao_consta"
            motivo = texto or None
        painel = f"{nome} ({partido}) — {texto or 'presente'}" if partido else f"{nome} — {texto or 'presente'}"
        out.append(
            {
                "nome": nome,
                "partido": partido,
                "estado": estado,
                "motivo_justificativa": motivo,
                "trecho_oficial": {"texto": _trecho(painel), "fonte": "painel_presenca", "pagina": None, "url": url},
            }
        )
    return out or None


# ---------------------------------------------------------------------------
# Resultados / votações (painel)
# ---------------------------------------------------------------------------
_MATERIA = re.compile(r"^(?P<tipo>.+?)\s+n[ºo°]\s*(?P<num>\d+)\s*/\s*(?P<ano>\d{4})", re.I)


def _resultado(txt: str) -> str:
    t = name_key(txt)
    for k, v in (("APROVAD", "aprovado"), ("REJEITAD", "rejeitado"), ("RETIRAD", "retirado"), ("ADIAD", "adiado")):
        if k in t:
            return v
    return "nao_informado"


def parse_results(html: str, url: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for art in soup.select("article.votacao-card"):
        h4 = art.find("h4")
        materia = clean_text(h4.get_text(" ", strip=True)) if h4 else ""
        badge = art.find("span")
        categoria = clean_text(badge.get_text()) if badge else ""
        fields: dict[str, str] = {}
        for dt in art.find_all("dt"):
            dd = dt.find_next_sibling("dd")
            if dd:
                fields[name_key(dt.get_text(" ", strip=True))] = clean_text(dd.get_text(" ", strip=True))
        stats: dict[str, int] = {}
        for box in art.select(".stat-box"):
            spans = box.find_all("span")
            if len(spans) >= 2:
                try:
                    stats[name_key(spans[1].get_text())] = int(clean_text(spans[0].get_text()))
                except ValueError:
                    pass
        res_el = art.select_one(".votacao-resultado")
        res_txt = clean_text(res_el.get_text(" ", strip=True)) if res_el else ""
        tipo_raw = name_key(fields.get("TIPO DE VOTACAO", ""))
        tipo_votacao = "nominal" if "NOMINAL" in tipo_raw else ("simbolica" if "SIMBOLICA" in tipo_raw else "nao_informado")
        presidente = fields.get("PRESIDIU RAM A VOTACAO", "")
        votos_raw = []
        for tr in art.select("table.votos-table tbody tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2:
                votos_raw.append((clean_text(tds[0].get_text(" ", strip=True)), clean_text(tds[1].get_text(" ", strip=True))))
        m = _MATERIA.match(materia)
        out.append(
            {
                "id": art.get("id") or materia,
                "categoria": categoria,
                "materia": materia,
                "materia_tipo": clean_text(m.group("tipo")) if m else materia,
                "materia_numero": int(m.group("num")) if m else None,
                "materia_ano": int(m.group("ano")) if m else None,
                "ementa": fields.get("EMENTA", ""),
                "autor": fields.get("AUTOR", ""),
                "presidente": presidente,
                "tipo_votacao": tipo_votacao,
                "resultado": _resultado(res_txt),
                "resultado_texto": res_txt,
                "quorum": stats.get("QUORUM"),
                "placar_painel": {
                    "sim": stats.get("SIM"),
                    "nao": stats.get("NAO"),
                    "abstencao": stats.get("ABSTENCAO"),
                    "total": stats.get("TOTAL DA VOTACAO"),
                },
                "votos_raw": votos_raw,
                "url_resultados": url,
            }
        )
    return out


def normalizar_votos(votacao: dict, resolver: AliasResolver) -> list[dict]:
    """Converte votos do painel. Só votação nominal gera voto individual."""
    if votacao["tipo_votacao"] != "nominal":
        return []
    pres_key = name_key(votacao.get("presidente", ""))
    votos = []
    for nome, voto_txt in votacao["votos_raw"]:
        v = VOTO_MAP.get(name_key(voto_txt))
        if v is None:
            log.info("Voto não reconhecido %r de %s", voto_txt, nome)
            continue
        if v == "nao_votou" and pres_key and name_key(nome) == pres_key:
            v = "nao_votou_presidencia"
        votos.append(
            {"vereador_id": resolver.resolve(nome), "nome": nome, "voto": v, "origem_voto": "nominal_explicita"}
        )
    return votos


def placar(votos: list[dict]) -> dict:
    p = {"sim": 0, "nao": 0, "abstencao": 0, "ausente": 0, "nao_votou": 0, "nao_votou_presidencia": 0}
    for v in votos:
        p[v["voto"]] = p.get(v["voto"], 0) + 1
    return p


# ---------------------------------------------------------------------------
# Ata (página + PDF)
# ---------------------------------------------------------------------------
def parse_ata_page(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().endswith(".pdf"):
            return {"publicada": True, "url_ata_pdf": href}
    txt = name_key(soup.get_text(" ", strip=True))
    return {"publicada": False, "url_ata_pdf": None, "nao_publicada_explicito": "ATA NAO PUBLICADA" in txt}


_PRESENTES = re.compile(
    r"(Estiveram presentes|Presentes)\s+(?:os|as)?\s*(?:senhores\s+|senhoras\s+)?(?:parlamentares|vereadores|vereadoras|edis)?\s*:?\s*(?P<nomes>.+?)\.\s",
    re.I | re.S,
)
_MATERIA_ATA = re.compile(
    r"(?P<tipo>Projeto de Lei Ordin[aá]ria|Projeto de Lei Complementar|Projeto de Decreto Legislativo|"
    r"Projeto de Resolu[cç][aã]o|Requerimento|Indica[cç][aã]o|Mo[cç][aã]o|Veto|Emenda[^\n,]{0,40}?)"
    r"\s*n[º°o.]*\s*0*(?P<num>\d+)\s*(?:de|/)\s*(?P<ano>\d{4})",
    re.I,
)
_DELIB = re.compile(
    r"(Proposi[cç][aã]o\s+(Aprovada|Rejeitada)|(aprovad[oa]s?|rejeitad[oa]s?)\s+por\s+(unanimidade|maioria)"
    r"|por\s+unanimidade)",
    re.I,
)


def analisar_texto_ata(paginas: list[str]) -> dict:
    """Extrai trechos literais (≤280 car.) com nº da página: presença e deliberações."""
    total = sum(len(p.strip()) for p in paginas)
    if total < 200:
        return {"status": "pdf_imagem_sem_texto", "paginas": len(paginas)}
    # texto corrido com marcação de página
    offsets, joined = [], ""
    for i, p in enumerate(paginas, start=1):
        offsets.append((len(joined), i))
        joined += p.replace("\n", " ") + " "

    def page_of(pos: int) -> int:
        pg = 1
        for off, n in offsets:
            if off <= pos:
                pg = n
        return pg

    res: dict = {"status": "pdf_texto", "paginas": len(paginas), "presentes_nomes": [], "trecho_presenca": None,
                 "deliberacoes": []}
    m = _PRESENTES.search(joined)
    if m:
        nomes_txt = m.group("nomes")
        nomes = [clean_text(x) for x in re.split(r",|\s+e\s+", nomes_txt) if clean_text(x)]
        res["presentes_nomes"] = [n for n in nomes if len(n.split()) >= 2 and len(n) < 80]
        res["trecho_presenca"] = {"texto": _trecho(m.group(0)), "pagina": page_of(m.start()), "fonte": "ata_pdf"}
    for d in _DELIB.finditer(joined):
        window_start = max(0, d.start() - 900)
        window = joined[window_start : d.start()]
        mats = list(_MATERIA_ATA.finditer(window))
        if not mats:
            continue
        mt = mats[-1]
        ini = window_start + mt.start()
        trecho_full = joined[ini : d.end()]
        texto = clean_text(trecho_full)
        if len(texto) > TRECHO_MAX:  # mantém início (matéria) e fim (resultado)
            texto = texto[:120].rstrip() + " […] " + texto[-(TRECHO_MAX - 127):].lstrip()
        frase = name_key(d.group(0))
        res["deliberacoes"].append(
            {
                "materia_numero": int(mt.group("num")),
                "materia_ano": int(mt.group("ano")),
                "materia_tipo": clean_text(mt.group("tipo")),
                "texto": texto,
                "pagina": page_of(ini),
                "unanimidade_literal": "UNANIMIDADE" in frase,
                "maioria_literal": "MAIORIA" in frase,
            }
        )
    return res


def analisar_pdf(conteudo: bytes) -> dict:
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
            paginas = [(p.extract_text() or "") for p in pdf.pages]
    except Exception as exc:  # PDF corrompido
        return {"status": "erro_leitura_pdf", "erro": str(exc)[:200]}
    return analisar_texto_ata(paginas)


def derivar_votos_unanimidade(delib: dict | None, presenca: list[dict], verificada: bool) -> list[dict]:
    """Votação simbólica: só gera votos se a ata disser literalmente 'por unanimidade'
    e a lista de presentes estiver verificada."""
    if not delib or not delib.get("unanimidade_literal") or not verificada:
        return []
    return [
        {"vereador_id": p.get("vereador_id"), "nome": p["nome"], "voto": "sim", "origem_voto": "unanimidade_em_ata"}
        for p in presenca
        if p["estado"] == "presente"
    ]


# ---------------------------------------------------------------------------
# Orquestração
# ---------------------------------------------------------------------------
def _sigla_from_tipo(tipo: str) -> str:
    from .classify import sigla_tipo

    t = name_key(tipo)
    if t.startswith("ATA"):
        return "ATA"
    return sigla_tipo(tipo)



def checar_consistencia(sessao: dict) -> dict:
    """Regra de consistência aplicada a toda sessão (nova ou reaproveitada do snapshot).

    Quem registrou voto nominal explícito estava no plenário. Se o painel de presença o
    marca ausente, o registro é contraditório e NÃO conta como falta. Se o painel não tem
    nenhum presente mas há votação nominal, a presença da sessão é não verificável.
    """
    presenca = sessao["presenca"]
    votantes = {
        x["vereador_id"]
        for v in sessao["votacoes"]
        for x in v["votos"]
        if x["vereador_id"] is not None and x["voto"] in ("sim", "nao", "abstencao") and x["origem_voto"] == "nominal_explicita"
    }
    alerta = sessao.get("alerta_qualidade")
    contraditorios = [p for p in presenca if p["estado"].startswith("ausencia") and p["vereador_id"] in votantes]
    for p in contraditorios:
        p["estado"] = "nao_consta"
        p["motivo_justificativa"] = None
        p["inconsistencia"] = "Painel de presença marca ausência, mas o vereador registrou voto nominal nesta sessão"
    if contraditorios:
        alerta = (
            f"{len(contraditorios)} registro(s) de ausência contradizem votos nominais da mesma sessão "
            "e não foram contados como falta"
        )
    if not sessao["sem_dados_verificaveis"] and presenca and votantes and not any(p["estado"] == "presente" for p in presenca):
        sessao["sem_dados_verificaveis"] = True
        alerta = (
            "Painel de presença sem nenhum vereador presente, embora haja votação nominal registrada: "
            "presença considerada não verificável nesta sessão"
        )
    sessao["alerta_qualidade"] = alerta
    sessao["resumo_presenca"] = {e: sum(1 for p in presenca if p["estado"] == e) for e in ESTADOS_PRESENCA}
    return sessao

def montar_sessao(
    meta: dict,
    presenca_html: str | None,
    resultados_html: str | None,
    ata_info: dict,
    ata_analise: dict | None,
    resolver: AliasResolver,
) -> dict:
    sid = meta["id"]
    urls = {
        "url_sessao": config.URLS["sessao_resumo"].format(id=sid),
        "url_pauta": config.URLS["sessao_pauta"].format(id=sid),
        "url_presenca": config.URLS["sessao_presenca"].format(id=sid),
        "url_resultados": config.URLS["sessao_resultados"].format(id=sid),
        "url_ata": config.URLS["sessao_ata"].format(id=sid),
        "url_ata_pdf": ata_info.get("url_ata_pdf"),
    }
    presenca = parse_presence(presenca_html, urls["url_presenca"]) if presenca_html else None
    ata_status = (
        "ata_nao_publicada" if not ata_info.get("publicada")
        else (ata_analise or {}).get("status", "nao_processada")
    )
    if presenca:
        status_leitura = "estruturado"
    elif ata_status == "pdf_texto" and (ata_analise or {}).get("presentes_nomes"):
        status_leitura = "pdf_texto"
        citados = {}
        for n in ata_analise["presentes_nomes"]:
            cid = resolver.resolve(n)
            if cid is not None:
                citados[cid] = n
        presenca = []
        for cid, n in citados.items():
            presenca.append({
                "nome": n, "partido": "", "estado": "presente", "motivo_justificativa": None,
                "trecho_oficial": {**ata_analise["trecho_presenca"], "url": urls["url_ata_pdf"]},
                "vereador_id": cid,
            })
    elif ata_status == "pdf_texto":
        status_leitura = "pdf_texto"
        presenca = []
    elif ata_status == "pdf_imagem_sem_texto":
        status_leitura = "pdf_imagem_sem_texto"
        presenca = []
    else:
        status_leitura = "ata_nao_publicada"
        presenca = []

    for p in presenca:
        if "vereador_id" not in p:
            p["vereador_id"] = resolver.resolve(p["nome"])
    verificada = status_leitura == "estruturado" or (status_leitura == "pdf_texto" and bool(presenca))
    sem_dados = not verificada

    resumo = {e: sum(1 for p in presenca if p["estado"] == e) for e in ESTADOS_PRESENCA}

    delibs = (ata_analise or {}).get("deliberacoes", []) if ata_status == "pdf_texto" else []
    votacoes = []
    for v in parse_results(resultados_html, urls["url_resultados"]) if resultados_html else []:
        votos = normalizar_votos(v, resolver)
        delib = next(
            (d for d in delibs if d["materia_numero"] == v["materia_numero"] and d["materia_ano"] == v["materia_ano"]),
            None,
        )
        if v["tipo_votacao"] == "simbolica":
            votos = derivar_votos_unanimidade(delib, presenca, verificada)
        if delib:
            trecho = {"texto": delib["texto"], "fonte": "ata_pdf", "pagina": delib["pagina"], "url": urls["url_ata_pdf"]}
        else:
            pp = v["placar_painel"]
            painel = (
                f"{v['materia']} — votação {v['tipo_votacao']}; "
                f"Sim {pp['sim']}, Não {pp['nao']}, Abstenção {pp['abstencao']}, Total {pp['total']}; "
                f"{v['resultado_texto'] or 'resultado não informado'}"
                + (f"; presidiu: {v['presidente']}" if v["presidente"] else "")
            )
            trecho = {"texto": _trecho(painel), "fonte": "painel_resultados", "pagina": None, "url": v["url_resultados"]}
        pl = placar(votos)
        explicitos = [x for x in votos if x["voto"] in ("sim", "nao", "abstencao")]
        divergencia = pl["nao"] > 0 or pl["abstencao"] > 0
        votacoes.append(
            {
                "id": f"{sid}-{v['id']}",
                "materia": v["materia"],
                "materia_sigla": _sigla_from_tipo(v["materia_tipo"]),
                "materia_numero": v["materia_numero"],
                "materia_ano": v["materia_ano"],
                "categoria": v["categoria"],
                "ementa": v["ementa"],
                "autor": v["autor"],
                "resultado": v["resultado"],
                "tipo_votacao": v["tipo_votacao"],
                "presidente": v["presidente"] or None,
                "quorum": v["quorum"],
                "placar": pl if votos else None,
                "placar_painel": v["placar_painel"],
                "unanime": bool(explicitos) and len({x["voto"] for x in explicitos}) == 1,
                "houve_divergencia": divergencia,
                "votos": votos,
                "trecho_oficial": trecho,
                "url_ata_pdf": urls["url_ata_pdf"],
                "url_resultados": v["url_resultados"],
            }
        )

    resumo = {e: sum(1 for p in presenca if p["estado"] == e) for e in ESTADOS_PRESENCA}

    return checar_consistencia({
        "id": sid,
        "numero": meta.get("numero"),
        "titulo": meta["titulo"],
        "tipo": tipo_sessao(meta["titulo"], meta.get("tipo_portal", "")),
        "data": meta["data"],
        "hora": meta.get("hora"),
        "status": meta.get("status"),
        **urls,
        "status_leitura": status_leitura,
        "status_ata": ata_status,
        "sem_dados_verificaveis": sem_dados,
        "alerta_qualidade": None,
        "ata": {k: v for k, v in (ata_analise or {}).items() if k in ("status", "paginas", "trecho_presenca")} or None,
        "resumo_presenca": resumo,
        "presenca": presenca,
        "votacoes": votacoes,
    })


_NUM_SESSAO = re.compile(r"^(\d+)")


def fetch_sessions(
    client: PoliteClient,
    resolver: AliasResolver,
    hoje: date,
    meses: int,
    previous: list[dict] | None,
) -> tuple[list[dict], dict]:
    cutoff = (hoje - timedelta(days=int(meses * 30.5))).isoformat()
    recheck = (hoje - timedelta(days=config.SESSOES_RECHECK_DIAS)).isoformat()
    prev_by_id = {s["id"]: s for s in (previous or [])}
    oldest_prev = min((s["data"] for s in prev_by_id.values()), default=None)
    # se o snapshot anterior já cobre o período, só precisamos varrer as páginas recentes
    stop_date = recheck if (oldest_prev and oldest_prev <= cutoff) else cutoff

    found, pages, completo = listing.crawl(
        client,
        config.URLS["sessoes_lista"],
        listing.parse_sessao_row,
        {},
        stop=lambda v: bool(v["data"]) and v["data"] < stop_date,
        max_pages=60,
    )
    metas = {int(k): v for k, v in found.items() if v["data"] and v["data"] >= cutoff}
    for sid, s in prev_by_id.items():
        if sid not in metas and s["data"] >= cutoff:
            metas[sid] = {"id": sid, "titulo": s["titulo"], "data": s["data"], "hora": s.get("hora"),
                          "status": s.get("status"), "tipo_portal": s.get("tipo")}
    log.info("Sessões no período: %d (listagem: %d páginas)", len(metas), pages)

    ata_cache = listing.load_cache("atas")
    novas_atas = 0
    stats = {"sessoes": 0, "reaproveitadas": 0, "baixadas": 0, "erros": 0, "atas_pdf_baixadas": 0}
    out = []
    for sid, meta in sorted(metas.items(), key=lambda kv: kv[1]["data"], reverse=True):
        m = _NUM_SESSAO.match(meta["titulo"])
        meta["numero"] = int(m.group(1)) if m else None
        if name_key(meta.get("status", "")) == "NAO INICIADA":
            continue
        prev = prev_by_id.get(sid)
        antiga = bool(prev) and prev["data"] < recheck
        if antiga and prev["status_ata"] in ("pdf_texto", "pdf_imagem_sem_texto", "erro_leitura_pdf"):
            out.append(checar_consistencia(prev))  # sessão consolidada: nada mais a mudar
            stats["reaproveitadas"] += 1
            continue
        if antiga and prev["status_ata"] == "ata_nao_publicada":
            # só verifica se a ata foi publicada desde a última execução (1 requisição)
            try:
                ata_info = parse_ata_page(client.get(config.URLS["sessao_ata"].format(id=sid), expect="html").text)
            except FetchError:
                ata_info = {"publicada": False}
            if not ata_info.get("publicada"):
                out.append(checar_consistencia(prev))
                stats["reaproveitadas"] += 1
                continue
        try:
            pres_html = client.get(config.URLS["sessao_presenca"].format(id=sid), expect="html").text
            res_html = client.get(config.URLS["sessao_resultados"].format(id=sid), expect="html").text
            ata_info = parse_ata_page(client.get(config.URLS["sessao_ata"].format(id=sid), expect="html").text)
        except FetchError as exc:
            stats["erros"] += 1
            log.warning("Sessão %s: falha ao coletar (%s)", sid, exc)
            if prev:
                out.append(checar_consistencia(prev))
            continue
        analise = None
        pdf_url = ata_info.get("url_ata_pdf")
        if pdf_url:
            analise = ata_cache.get(pdf_url)
            if analise is None and novas_atas < config.MAX_NOVAS_ATAS_POR_EXECUCAO:
                try:
                    pdf = client.get(pdf_url, expect="pdf").content
                    analise = analisar_pdf(pdf)
                    ata_cache[pdf_url] = analise
                    novas_atas += 1
                    stats["atas_pdf_baixadas"] += 1
                except FetchError as exc:
                    log.warning("Ata %s indisponível: %s", pdf_url, exc)
        out.append(montar_sessao(meta, pres_html, res_html, ata_info, analise, resolver))
        stats["baixadas"] += 1
    listing.save_cache("atas", ata_cache)
    stats["sessoes"] = len(out)
    stats["nomes_nao_resolvidos"] = resolver.log_unresolved("sessões")
    out.sort(key=lambda s: (s["data"], s.get("hora") or ""), reverse=True)
    return out, stats
