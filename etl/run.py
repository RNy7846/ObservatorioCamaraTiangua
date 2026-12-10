"""Pipeline completo: `python -m etl.run`.

Cada fonte é coletada de forma independente. Se uma falhar, o snapshot anterior
é preservado (etl/storage.py) e o problema vai para metadata.json.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import traceback
from datetime import date, datetime, timezone

from . import aggregate, config, storage
from .councilor_aliases import AliasResolver
from .http import PoliteClient
from .normalize import name_key
from .sessions import fetch_sessions
from .sources import councilors as src_councilors
from .sources import finance, legislative
from .tce import conferencia

log = logging.getLogger("etl.run")

SIGLAS_PROJETOS = {"PLO", "PLC", "PDL", "PRE", "ELOM"}


def _today() -> date:
    override = os.environ.get("OBS_TODAY")
    return date.fromisoformat(override) if override else date.today()


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class Fonte:
    def __init__(self, nome: str, urls: list[str]):
        self.nome = nome
        self.urls = urls
        self.status = "ok"
        self.mensagens: list[str] = []
        self.registros = 0
        self.duracao_s = 0.0

    def as_dict(self):
        return {
            "status": self.status,
            "registros": self.registros,
            "mensagens": self.mensagens[:20],
            "urls_oficiais": self.urls,
            "duracao_s": round(self.duracao_s, 1),
        }


def coletar(fonte: Fonte, fn, *args, **kwargs):
    t0 = time.monotonic()
    try:
        result = fn(*args, **kwargs)
        return result
    except Exception as exc:  # noqa: BLE001 — qualquer falha vira status "erro"
        fonte.status = "erro"
        fonte.mensagens.append(f"{type(exc).__name__}: {exc}")
        log.error("Fonte %s falhou: %s", fonte.nome, exc)
        log.debug(traceback.format_exc())
        return None
    finally:
        fonte.duracao_s = time.monotonic() - t0


def _items(nome: str, key: str = "items"):
    prev = storage.load_json(storage.data_path(nome))
    return (prev or {}).get(key) if isinstance(prev, dict) else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ETL do Observatório Legislativo de Tianguá")
    ap.add_argument("--skip-tce", action="store_true", help="não consultar a API do TCE-CE")
    ap.add_argument("--only", nargs="*", help="limitar a fontes (despesas contratos leis vereadores sessoes)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    hoje = _today()
    gerado = _now_iso()
    ano_min = hoje.year - 2
    only = set(args.only or [])
    want = (lambda n: not only or n in only)

    U = config.URLS
    fontes = {
        "despesas": Fonte("despesas", [U["despesas_export"].format(tab=t) for t in finance.TABS]),
        "contratos": Fonte("contratos", [U["contratos_export"], U["contratos_lista"]]),
        "leis": Fonte("leis", [U["leis_lista"]]),
        "vereadores": Fonte("vereadores", [U["parlamentares"], U["mesa"]]),
        "proposicoes": Fonte("proposicoes", [U["proposicoes_export"].format(leg=config.LEGISLATURA_ATUAL)]),
        "diarias": Fonte("diarias", [U["diarias_export"]]),
        "sessoes": Fonte("sessoes", [U["sessoes_lista"]]),
        "tce": Fonte("tce", [config.TCE_API + "/notas_empenhos.json"]),
    }
    publicados: list[storage.PublishResult] = []

    with PoliteClient() as client:
        # ---------------- Despesas
        expenses = None
        if want("despesas"):
            res = coletar(fontes["despesas"], finance.fetch_expenses, client, ano_min)
            if res:
                expenses, warns = res
                if warns:
                    fontes["despesas"].status = "parcial"
                    fontes["despesas"].mensagens += warns[:10]
        pub = storage.safe_publish(
            "expenses.json",
            {"gerado_em": gerado, "ano_minimo": ano_min, "items": expenses} if expenses else None,
            min_records=50,
        )
        publicados.append(pub)
        expenses = expenses or _items("expenses.json") or []
        fontes["despesas"].registros = len(expenses)
        if pub.status != "ok" and fontes["despesas"].status == "ok":
            fontes["despesas"].status = "parcial"
            fontes["despesas"].mensagens.append(pub.mensagem)

        # ---------------- Contratos
        contracts = None
        if want("contratos"):
            contracts = coletar(fontes["contratos"], finance.fetch_contracts, client, hoje, ano_min)
        pub = storage.safe_publish("contracts.json", {"gerado_em": gerado, "items": contracts} if contracts else None)
        publicados.append(pub)
        contracts = contracts or _items("contracts.json") or []
        fontes["contratos"].registros = len(contracts)

        # ---------------- Vereadores (base) — necessário para proposições, diárias e sessões
        councilors = None
        if want("vereadores") or want("sessoes"):
            councilors = coletar(fontes["vereadores"], src_councilors.fetch_councilors, client)
            fontes["vereadores"].registros = len(councilors or [])
        if not councilors:
            prev = _items("councilors.json", "vereadores") or []
            councilors = [{k: v for k, v in c.items() if k in (
                "id", "nome_parlamentar", "partido", "foto", "url_perfil", "url_materias", "nome_civil",
                "email", "cargo", "cargo_mesa")} for c in prev]
        resolver = AliasResolver(councilors)
        autor_map = {name_key(c["nome_parlamentar"]): c["id"] for c in councilors}

        # ---------------- Leis e proposições
        laws = None
        if want("leis"):
            laws = coletar(fontes["leis"], legislative.fetch_laws, client, [hoje.year, hoje.year - 1, hoje.year - 2])
        props = None
        if want("vereadores"):
            props = coletar(fontes["proposicoes"], legislative.fetch_propositions, client, autor_map)
        prev_laws = storage.load_json(storage.data_path("laws.json")) or {}
        laws_out = laws if laws is not None else prev_laws.get("items")
        projetos = (
            [p for p in props if p["sigla"] in SIGLAS_PROJETOS] if props is not None else prev_laws.get("projetos", [])
        )
        pub = storage.safe_publish(
            "laws.json",
            {"gerado_em": gerado, "items": laws_out, "projetos": projetos} if laws_out else None,
        )
        publicados.append(pub)
        laws_out = laws_out or []
        fontes["leis"].registros = len(laws_out)
        fontes["proposicoes"].registros = len(props or [])

        # ---------------- Diárias
        diarias_por_vereador: dict[int, list[dict]] = {}
        if want("vereadores"):
            rows = coletar(fontes["diarias"], src_councilors.fetch_diarias, client)
            if rows:
                diarias_por_vereador, nao_resolvidos = src_councilors.parse_diarias(rows, resolver)
                fontes["diarias"].registros = sum(len(v) for v in diarias_por_vereador.values())
                if nao_resolvidos:
                    fontes["diarias"].mensagens.append(
                        f"{len(nao_resolvidos)} beneficiários com cargo de vereador não pertencem à legislatura atual "
                        "ou não têm nome civil idêntico — não atribuídos"
                    )

        # ---------------- Sessões
        prev_sessions = _items("sessions.json", "sessoes")
        sessions = None
        stats_sessoes = {}
        if want("sessoes"):
            res = coletar(
                fontes["sessoes"], fetch_sessions, client, resolver, hoje, config.MESES_HISTORICO, prev_sessions
            )
            if res:
                sessions, stats_sessoes = res
                fontes["sessoes"].mensagens.append(
                    f"{stats_sessoes.get('baixadas', 0)} sessões coletadas, {stats_sessoes.get('reaproveitadas', 0)} "
                    f"reaproveitadas do snapshot anterior, {stats_sessoes.get('atas_pdf_baixadas', 0)} atas PDF lidas"
                )
                if stats_sessoes.get("erros"):
                    fontes["sessoes"].status = "parcial"
        sessions_ok = sessions is not None
        sessions = sessions if sessions is not None else (prev_sessions or [])
        fontes["sessoes"].registros = len(sessions)
        cobertura = aggregate.cobertura_sessoes(sessions, hoje)
        pub = storage.safe_publish(
            "sessions.json",
            {"gerado_em": gerado, "cobertura": cobertura, "sessoes": sessions} if sessions_ok else None,
        )
        publicados.append(pub)

        # ---------------- TCE-CE (conferência)
        conf_tce = None
        if not args.skip_tce and expenses and want("despesas"):
            conf_tce = coletar(fontes["tce"], conferencia, client, expenses, hoje)
            fontes["tce"].registros = sum(m.get("tce_quantidade") or 0 for m in (conf_tce or {}).get("meses", []))
        else:
            fontes["tce"].status = "nao_executado"

        requests_made = client.requests_made

    # ---------------- councilors.json
    prev_c = storage.load_json(storage.data_path("councilors.json")) or {}
    prev_by_id = {c["id"]: c for c in prev_c.get("vereadores", [])}
    vereadores = []
    for c in councilors:
        cid = c["id"]
        if props is not None:
            minhas = [p for p in props if p["vereador_id"] == cid]
            prop_block = aggregate.bloco_proposicoes(minhas, hoje)
            timeline = [aggregate._compacta(p) for p in minhas]
        else:
            prop_block = prev_by_id.get(cid, {}).get("recortes")
            timeline = prev_by_id.get(cid, {}).get("proposicoes", [])
        if diarias_por_vereador or fontes["diarias"].status == "ok" and want("vereadores"):
            diarias = aggregate.bloco_diarias(diarias_por_vereador.get(cid), hoje)
        else:
            diarias = prev_by_id.get(cid, {}).get("diarias")
        vereadores.append(
            {
                **c,
                "recortes": prop_block,
                "proposicoes": timeline,
                "diarias": diarias,
                "atuacao_plenario": aggregate.bloco_plenario(cid, sessions, hoje),
            }
        )
    pub = storage.safe_publish(
        "councilors.json",
        {"gerado_em": gerado, "recortes": aggregate.recortes(hoje), "vereadores": vereadores},
        min_records=9,
    )
    publicados.append(pub)

    # ---------------- summary.json
    fin = aggregate.resumo_financeiro(expenses, contracts, hoje) if expenses else None
    leis_res = aggregate.resumo_leis(laws_out) if laws_out else None
    summary = None
    if fin and leis_res:
        summary = {
            "gerado_em": gerado,
            "populacao_fonte": config.POPULACAO_FONTE,
            "financeiro": fin,
            "leis": leis_res,
            "plenario": cobertura,
        }
    publicados.append(storage.safe_publish("summary.json", summary))

    # ---------------- metadata.json
    for p in publicados:
        if p.status != "ok":
            log.warning("%s: %s", p.arquivo, p.mensagem)
    status_geral = "ok"
    if any(f.status == "erro" for f in fontes.values()):
        status_geral = "parcial"
    if all(f.status == "erro" for k, f in fontes.items() if k != "tce"):
        status_geral = "erro"
    metadata = {
        "ultima_atualizacao": gerado,
        "data_referencia": hoje.isoformat(),
        "status_geral": status_geral,
        "fontes": {k: f.as_dict() for k, f in fontes.items()},
        "arquivos": {p.arquivo: {"status": p.status, "registros": p.registros, "mensagem": p.mensagem} for p in publicados},
        "conferencia_tce": conf_tce,
        "requisicoes_http": requests_made,
        "portal_oficial": config.BASE_URL,
        "populacao": {"valores": config.POPULACAO_IBGE, "fonte": config.POPULACAO_FONTE},
    }
    prev_meta = storage.load_json(storage.data_path("metadata.json")) or {}
    if prev_meta.get("ultima_atualizacao"):
        metadata["atualizacao_anterior"] = prev_meta["ultima_atualizacao"]
    if prev_meta.get("conectividade"):
        metadata["conectividade"] = prev_meta["conectividade"]
    if status_geral != "ok":
        metadata["ultima_sincronizacao_completa"] = prev_meta.get("ultima_sincronizacao_completa")
    else:
        metadata["ultima_sincronizacao_completa"] = gerado
    storage.write_json_atomic(storage.data_path("metadata.json"), metadata)
    log.info("Concluído: status %s, %d requisições", status_geral, requests_made)
    if status_geral != "ok":
        # Não derruba o workflow: snapshots válidos foram preservados e o alerta está no metadata.json
        print(f"::warning::ETL terminou com status '{status_geral}'. Veja metadata.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
