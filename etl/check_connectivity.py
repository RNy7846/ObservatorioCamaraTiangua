"""Diagnóstico de conectividade do runner: `python -m etl.check_connectivity`.

Testa cada endpoint com timeout curto (15 s) e imprime uma tabela com status,
tempo, tamanho e indício de bloqueio (403, timeout, challenge HTML no lugar de
CSV/JSON). Nunca aborta o pipeline: sempre sai com código 0 e grava o resultado
em metadata.json (campo ``conectividade``) preservando o restante do arquivo.
Use ``--strict`` para sair com 1 quando TODAS as fontes da Câmara falharem.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone

import httpx

from . import config, storage

TIMEOUT = 15.0
CHALLENGE = ("cf-chl", "captcha", "challenge", "just a moment", "access denied", "attention required")


def endpoints() -> list[tuple[str, str, str, str | None]]:
    U = config.URLS
    return [
        # (nome, url, tipo esperado, página de aquecimento p/ Referer)
        ("camara:despesas", U["despesas_export"].format(tab="pagamentos"), "csv", None),
        ("camara:contratos", U["contratos_export"], "json", U["contratos_lista"]),
        ("camara:leis", U["leis_lista"], "html", None),
        ("camara:parlamentares", U["parlamentares"], "html", None),
        ("camara:proposicoes", U["proposicoes_lista"] + f"?legislatura={config.LEGISLATURA_ATUAL}", "html", None),
        ("camara:sessoes", U["sessoes_lista"], "html", None),
        ("tce:municipios", f"{config.TCE_API}/municipios.json", "json", None),
    ]


def diagnosticar(resp: httpx.Response | None, expect: str, erro: str | None) -> str:
    if erro:
        return "TIMEOUT (possível bloqueio de IP/geo)" if "Timeout" in erro else f"ERRO DE REDE: {erro}"
    assert resp is not None
    ctype = resp.headers.get("content-type", "").lower()
    if resp.status_code == 403:
        return "403 — provável bloqueio geográfico/WAF"
    if resp.status_code == 429:
        return "429 — rate limit"
    if resp.status_code >= 400:
        return f"HTTP {resp.status_code}"
    body = resp.text[:3000].lower() if "text" in ctype or "json" in ctype else ""
    if expect != "html" and "text/html" in ctype:
        if any(m in body for m in CHALLENGE):
            return "CHALLENGE HTML no lugar de dados (WAF/anti-bot)"
        return "HTML no lugar de dados (possível bloqueio)"
    if expect == "html" and any(m in body for m in CHALLENGE[:3]):
        return "CHALLENGE HTML (WAF/anti-bot)"
    return "OK"


def run(min_interval: float = 1.5) -> list[dict]:
    rows = []
    with httpx.Client(headers={"User-Agent": config.USER_AGENT}, timeout=TIMEOUT, follow_redirects=True) as c:
        for nome, url, expect, warm in endpoints():
            erro = None
            resp = None
            t0 = time.monotonic()
            try:
                if warm:
                    c.get(warm)
                    time.sleep(min_interval)
                    t0 = time.monotonic()
                resp = c.get(url, headers={"Referer": warm} if warm else {})
            except Exception as exc:  # noqa: BLE001
                erro = f"{type(exc).__name__}"
            dt = time.monotonic() - t0
            diag = diagnosticar(resp, expect, erro)
            rows.append(
                {
                    "fonte": nome,
                    "url": url,
                    "http_status": resp.status_code if resp is not None else None,
                    "tempo_s": round(dt, 2),
                    "bytes": len(resp.content) if resp is not None else 0,
                    "content_type": resp.headers.get("content-type", "") if resp is not None else "",
                    "diagnostico": diag,
                    "ok": diag == "OK",
                }
            )
            time.sleep(min_interval)
    return rows


def imprimir(rows: list[dict]) -> None:
    header = f"{'FONTE':22} {'HTTP':>5} {'TEMPO':>7} {'BYTES':>10}  DIAGNÓSTICO / URL"
    print(header)
    print("-" * 110)
    for r in rows:
        print(
            f"{r['fonte']:22} {str(r['http_status'] or '-'):>5} {r['tempo_s']:>6.2f}s {r['bytes']:>10}  "
            f"{r['diagnostico']}\n{'':48}{r['url']}"
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--no-write", action="store_true", help="não gravar em metadata.json")
    args = ap.parse_args(argv)
    rows = run()
    imprimir(rows)
    camara = [r for r in rows if r["fonte"].startswith("camara:")]
    camara_ok = sum(r["ok"] for r in camara)
    tce_ok = all(r["ok"] for r in rows if r["fonte"].startswith("tce:"))
    alerta = None
    if camara_ok == 0:
        alerta = (
            "Nenhum endpoint da Câmara respondeu a partir deste runner (possível bloqueio de IP/WAF). "
            "Snapshots anteriores serão preservados" + ("; API do TCE-CE acessível para conferência." if tce_ok else ".")
        )
    elif camara_ok < len(camara):
        alerta = f"{len(camara) - camara_ok} de {len(camara)} endpoints da Câmara com problema."
    if alerta:
        print(f"\n::warning::{alerta}")
    if not args.no_write:
        path = storage.data_path("metadata.json")
        meta = storage.load_json(path) or {}
        meta["conectividade"] = {
            "verificado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "camara_ok": camara_ok,
            "camara_total": len(camara),
            "tce_ok": tce_ok,
            "alerta": alerta,
            "endpoints": rows,
        }
        storage.write_json_atomic(path, meta)
    if args.strict and camara_ok == 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
