"""Conferência contábil com a API de Dados Abertos do TCE-CE (SIM).

LGPD: a API do TCE devolve CPF completo de gestores e credores. Este módulo
lê SOMENTE contagens e somas por mês — nenhum campo pessoal é guardado.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from datetime import date

from . import config
from .http import FetchError, PoliteClient
from .normalize import to_cents

log = logging.getLogger("etl.tce")


def empenhos_mensais(client: PoliteClient, ano: int, ate_mes: int) -> dict:
    meses = {}
    for m in range(1, ate_mes + 1):
        url = f"{config.TCE_API}/notas_empenhos.json"
        params = {
            "codigo_municipio": config.TCE_CODIGO_MUNICIPIO,
            "exercicio_orcamento": f"{ano}00",
            "codigo_orgao": config.TCE_CODIGO_ORGAO_CAMARA,
            "data_referencia_empenho": f"{ano}{m:02d}",
        }
        try:
            resp = client.get(url, expect="json", params=params)
        except FetchError as exc:
            log.warning("TCE-CE %d/%02d indisponível: %s", m, ano, exc)
            meses[m] = None
            continue
        content = json.loads(resp.content.decode("utf-8")).get("rsp", {}).get("_content", []) or []
        total = sum(to_cents(r.get("valor_empenhado") or "0") for r in content)
        meses[m] = {"quantidade": len(content), "valor": round(total / 100, 2)}
    return meses


def conferencia(client: PoliteClient, expenses: list[dict], hoje: date) -> dict:
    ano = max((e["ano"] for e in expenses), default=hoje.year)
    ate = max((e["mes"] for e in expenses if e["ano"] == ano), default=hoje.month)
    tce = empenhos_mensais(client, ano, ate)
    portal: dict[int, int] = defaultdict(int)
    qtd: dict[int, int] = defaultdict(int)
    for e in expenses:
        if e["ano"] == ano and e["etapa"] == "empenho":
            portal[e["mes"]] += e["valor_centavos"]
            qtd[e["mes"]] += 1
    linhas = []
    for m in range(1, ate + 1):
        t = tce.get(m)
        linhas.append(
            {
                "mes": m,
                "portal_quantidade": qtd[m],
                "portal_empenhado": round(portal[m] / 100, 2),
                "tce_quantidade": t["quantidade"] if t else None,
                "tce_empenhado": t["valor"] if t else None,
            }
        )
    ok = [l for l in linhas if l["tce_empenhado"] is not None]
    return {
        "ano": ano,
        "fonte": f"{config.TCE_API}/notas_empenhos.json (município {config.TCE_CODIGO_MUNICIPIO}, órgão {config.TCE_CODIGO_ORGAO_CAMARA})",
        "observacao": (
            "Comparação apenas informativa: o TCE recebe os dados do SIM com defasagem e pode registrar "
            "empenhos por data de referência diferente da data publicada no portal."
        ),
        "meses": linhas,
        "total_portal": round(sum(l["portal_empenhado"] for l in ok), 2),
        "total_tce": round(sum(l["tce_empenhado"] for l in ok), 2),
    }
