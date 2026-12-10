"""Agregações pré-calculadas para a interface (summary.json e blocos de vereadores)."""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import config
from .finance_labels import ROTULO_TIPO
from .mappings import MACROCATEGORIAS, TEMA_HOMENAGENS
from .sources.finance import CREDOR_NAO_INFORMADO


MESES_ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _r(x: float) -> float:
    return round(x, 2)


# ---------------------------------------------------------------------------
# Finanças
# ---------------------------------------------------------------------------
def resumo_financeiro(expenses: list[dict], contracts: list[dict], hoje: date) -> dict:
    by_year: dict[int, dict] = defaultdict(lambda: {"empenho": 0, "liquidacao": 0, "pagamento": 0})
    monthly: dict[int, dict[int, dict]] = defaultdict(lambda: defaultdict(lambda: {"empenho": 0, "liquidacao": 0, "pagamento": 0}))
    for e in expenses:
        by_year[e["ano"]][e["etapa"]] += e["valor_centavos"]
        monthly[e["ano"]][e["mes"]][e["etapa"]] += e["valor_centavos"]

    anos = sorted(by_year, reverse=True)
    por_ano = {}
    for ano in anos:
        meses_com_dado = sorted(m for m, v in monthly[ano].items() if any(v.values()))
        ultimo_mes = meses_com_dado[-1] if meses_com_dado else 0
        pagos = [e for e in expenses if e["ano"] == ano and e["etapa"] == "pagamento"]
        total_pago = by_year[ano]["pagamento"]
        pop, pop_ref = config.populacao_para_ano(ano)

        # variação YoY no mesmo período (jan → último mês com dado)
        yoy = None
        if ano - 1 in by_year and ultimo_mes:
            ant = sum(v["pagamento"] for m, v in monthly[ano - 1].items() if m <= ultimo_mes)
            if ant:
                yoy = {
                    "periodo": "jan" if ultimo_mes == 1 else f"jan–{MESES_ABREV[ultimo_mes - 1]}",
                    "pago_anterior": _r(ant / 100),
                    "variacao_pct": _r((total_pago - ant) / ant * 100),
                }

        serie = []
        valores_pago = [monthly[ano][m]["pagamento"] / 100 for m in range(1, 13)]
        mes_limite = ultimo_mes or 12
        considerados = valores_pago[:mes_limite]
        media = statistics.mean(considerados) if considerados else 0
        dp = statistics.pstdev(considerados) if len(considerados) > 1 else 0
        limiar = media + 1.5 * dp
        for m in range(1, mes_limite + 1):
            v = monthly[ano][m]
            janela = valores_pago[max(0, m - 3) : m]
            serie.append(
                {
                    "mes": m,
                    "empenhado": _r(v["empenho"] / 100),
                    "liquidado": _r(v["liquidacao"] / 100),
                    "pago": _r(v["pagamento"] / 100),
                    "media_movel_3m": _r(sum(janela) / len(janela)) if janela else 0,
                    "atipico": bool(dp and v["pagamento"] / 100 > limiar),
                }
            )

        cat = Counter()
        for e in pagos:
            cat[e["categoria"]] += e["valor_centavos"]
        categorias = [
            {"categoria": c, "valor": _r(cat[c] / 100), "pct": _r(cat[c] / total_pago * 100) if total_pago else 0}
            for c in MACROCATEGORIAS
        ]

        forn = Counter()
        forn_doc: dict[str, str | None] = {}
        for e in pagos:
            if e["credor"] == CREDOR_NAO_INFORMADO:
                continue
            forn[e["credor"]] += e["valor_centavos"]
            forn_doc.setdefault(e["credor"], e["documento"])
        total_identificado = sum(forn.values())
        acumulado = 0
        top = []
        for nome, v in forn.most_common(15):
            acumulado += v
            top.append(
                {
                    "fornecedor": nome,
                    "documento": forn_doc.get(nome),
                    "valor": _r(v / 100),
                    "pct": _r(v / total_pago * 100) if total_pago else 0,
                    "pct_acumulado": _r(acumulado / total_pago * 100) if total_pago else 0,
                }
            )

        por_ano[str(ano)] = {
            "ano": ano,
            "ultimo_mes_com_dado": ultimo_mes,
            "total_empenhado": _r(by_year[ano]["empenho"] / 100),
            "total_liquidado": _r(by_year[ano]["liquidacao"] / 100),
            "total_pago": _r(total_pago / 100),
            "populacao": pop,
            "populacao_ano_referencia": pop_ref,
            "custo_per_capita": _r(total_pago / 100 / pop) if pop else None,
            "variacao_yoy": yoy,
            "serie_mensal": serie,
            "limiar_atipico": _r(limiar),
            "por_categoria": categorias,
            "top_fornecedores": top,
            "pago_credor_nao_informado": _r((total_pago - total_identificado) / 100),
            "n_pagamentos": len(pagos),
        }

    vigentes = [c for c in contracts if c["vigente"]]
    return {
        "anos": anos,
        "ano_padrao": anos[0] if anos else hoje.year,
        "por_ano": por_ano,
        "contratos": {
            "vigentes": len(vigentes),
            "valor_vigentes": _r(sum(c["valor_atualizado"] for c in vigentes)),
            "por_ano": {
                str(a): sum(1 for c in contracts if c["ano"] == a) for a in sorted({c["ano"] for c in contracts if c["ano"]})
            },
        },
    }


# ---------------------------------------------------------------------------
# Leis
# ---------------------------------------------------------------------------
def resumo_leis(laws: list[dict]) -> dict:
    por_ano = {}
    for ano in sorted({l["ano"] for l in laws}, reverse=True):
        items = [l for l in laws if l["ano"] == ano]
        subs = sum(1 for l in items if l["tipo_impacto"] == "substantiva")
        meses = []
        for m in range(1, 13):
            mm = [l for l in items if l["data"] and int(l["data"][5:7]) == m]
            meses.append({
                "mes": m,
                "substantivas": sum(1 for l in mm if l["tipo_impacto"] == "substantiva"),
                "simbolicas": sum(1 for l in mm if l["tipo_impacto"] == "simbolica"),
            })
        temas = Counter(l["tema_principal"] for l in items)
        por_ano[str(ano)] = {
            "total": len(items),
            "substantivas": subs,
            "simbolicas": len(items) - subs,
            "pct_substantivas": _r(subs / len(items) * 100) if items else 0,
            "por_mes": meses,
            "por_tema": [{"tema": t, "quantidade": n} for t, n in temas.most_common()],
            "por_tipo": dict(Counter(l["tipo"] for l in items)),
        }
    return {"por_ano": por_ano}


# ---------------------------------------------------------------------------
# Vereadores
# ---------------------------------------------------------------------------
def recortes(hoje: date) -> dict[str, str]:
    return {
        "90d": (hoje - timedelta(days=90)).isoformat(),
        "ano_atual": f"{hoje.year}-01-01",
        "mandato": config.MANDATO_INICIO,
    }


def _tipo_predominante(por_grupo: Counter, temas: Counter, simb: int, total: int) -> str:
    if not total:
        return "Sem proposições no período"
    if simb / total > 0.5:
        return "Maioria: Homenagens/Denominações"
    grupo, _ = por_grupo.most_common(1)[0]
    tema_subst = [t for t, _ in temas.most_common() if t != TEMA_HOMENAGENS]
    rotulo = ROTULO_TIPO.get(grupo, grupo)
    if tema_subst:
        return f"Mais focado em {rotulo} sobre {tema_subst[0]}"
    return f"Mais focado em {rotulo}"


def _compacta(p: dict) -> dict:
    ementa = p["ementa"]
    return {
        "id": p["id"],
        "data": p["data"],
        "sigla": p["sigla"],
        "tipo": p["tipo"],
        "numero": p["numero"],
        "ano": p["ano"],
        "ementa": ementa,
        "ementa_resumida": ementa if len(ementa) <= 160 else ementa[:157].rstrip() + "…",
        "tema": p["tema_principal"],
        "impacto": p["tipo_impacto"],
        "em_tramitacao": p["em_tramitacao"],
        "url": p["url"],
    }


def bloco_proposicoes(props: list[dict], hoje: date) -> dict:
    from .mappings import GRUPO_TIPO

    out = {}
    for nome, inicio in recortes(hoje).items():
        items = [p for p in props if p["data"] and p["data"] >= inicio]
        grupos = Counter(GRUPO_TIPO.get(p["sigla"], "Outros") for p in items)
        temas = Counter(p["tema_principal"] for p in items)
        simb = sum(1 for p in items if p["tipo_impacto"] == "simbolica")
        total = len(items)
        top_temas = [{"tema": t, "quantidade": n} for t, n in temas.most_common(3)]
        tema_subst = next((t for t, _ in temas.most_common() if t != TEMA_HOMENAGENS), None)
        if total and simb / total > 0.5:
            destaque = "Maioria: Homenagens/Denominações"
        elif tema_subst:
            destaque = f"Destaque em {tema_subst}"
        else:
            destaque = None
        out[nome] = {
            "inicio": inicio,
            "total_proposicoes": total,
            "por_tipo": {k: grupos.get(k, 0) for k in ("PLO", "PDL", "Requerimento", "Indicacao", "Mocao", "Outros")},
            "substantivas_vs_simbolicas": {
                "substantivas": total - simb,
                "simbolicas": simb,
                "pct_substantivas": _r((total - simb) / total * 100) if total else None,
                "pct_simbolicas": _r(simb / total * 100) if total else None,
            },
            "plo_substantivos": sum(1 for p in items if p["sigla"] in ("PLO", "PLC") and p["tipo_impacto"] == "substantiva"),
            "top_temas": top_temas,
            "tipo_predominante": _tipo_predominante(grupos, temas, simb, total),
            "destaque": destaque,
            "ultimas_atividades": [_compacta(p) for p in items[:10]],
        }
    return out


def bloco_diarias(diarias: list[dict] | None, hoje: date) -> dict | None:
    if not diarias:
        return None
    out = {}
    for nome, inicio in recortes(hoje).items():
        items = [d for d in diarias if d["data"] and d["data"] >= inicio]
        out[nome] = {
            "registros": len(items),
            "quantidade_diarias": sum(d["quantidade"] for d in items),
            "valor_total": _r(sum(d["valor"] for d in items)),
        }
    out["registros_recentes"] = sorted(diarias, key=lambda d: d["data"] or "", reverse=True)[:20]
    return out


def bloco_plenario(cid: int, sessions: list[dict], hoje: date) -> dict:
    def calc(inicio: str) -> dict:
        pres = aj = anj = verif = 0
        for s in sessions:
            if s["data"] < inicio or s["sem_dados_verificaveis"]:
                continue
            reg = next((p for p in s["presenca"] if p.get("vereador_id") == cid), None)
            if not reg or reg["estado"] == "nao_consta":
                continue
            verif += 1
            if reg["estado"] == "presente":
                pres += 1
            elif reg["estado"] == "ausencia_justificada":
                aj += 1
            elif reg["estado"] == "ausencia_nao_justificada":
                anj += 1
        # alinhamento com a maioria: só votações não unânimes, com voto explícito do vereador
        alinhado = consideradas = 0
        for s in sessions:
            if s["data"] < inicio:
                continue
            for v in s["votacoes"]:
                explicitos = [x for x in v["votos"] if x["voto"] in ("sim", "nao", "abstencao") and x["origem_voto"] == "nominal_explicita"]
                if len({x["voto"] for x in explicitos}) < 2:
                    continue
                meu = next((x for x in explicitos if x["vereador_id"] == cid), None)
                if not meu:
                    continue
                cont = Counter(x["voto"] for x in explicitos).most_common()
                if len(cont) > 1 and cont[0][1] == cont[1][1]:
                    continue  # empate: não há maioria definida
                consideradas += 1
                alinhado += meu["voto"] == cont[0][0]
        return {
            "sessoes_verificadas": verif,
            "presencas": pres,
            "ausencias_justificadas": aj,
            "ausencias_nao_justificadas": anj,
            "taxa_presenca_pct": _r(pres / verif * 100) if verif else None,
            "votacoes_divergentes_consideradas": consideradas,
            "taxa_alinhamento_maioria_pct": _r(alinhado / consideradas * 100) if consideradas else None,
        }

    ultimos = []
    for s in sessions:
        for v in s["votacoes"]:
            meu = next((x for x in v["votos"] if x["vereador_id"] == cid), None)
            if meu:
                ultimos.append({
                    "data": s["data"],
                    "sessao_id": s["id"],
                    "sessao": s["titulo"],
                    "materia": v["materia"],
                    "ementa": v["ementa"][:200],
                    "voto": meu["voto"],
                    "origem_voto": meu["origem_voto"],
                    "resultado": v["resultado"],
                    "tipo_votacao": v["tipo_votacao"],
                    "houve_divergencia": v["houve_divergencia"],
                    "url_resultados": v["url_resultados"],
                    "url_ata_pdf": v["url_ata_pdf"],
                })
    ultimos.sort(key=lambda x: x["data"], reverse=True)
    bloco = {nome: calc(inicio) for nome, inicio in recortes(hoje).items()}
    bloco["ultimos_votos"] = ultimos[:15]
    # atalhos no nível raiz (recorte de todo o período coletado), conforme especificação
    bloco.update({k: v for k, v in bloco["mandato"].items()})
    return bloco


def cobertura_sessoes(sessions: list[dict], hoje: date) -> dict:
    out = {}
    for nome, inicio in recortes(hoje).items():
        ss = [s for s in sessions if s["data"] >= inicio]
        out[nome] = {
            "total": len(ss),
            "verificaveis": sum(1 for s in ss if not s["sem_dados_verificaveis"]),
            "por_status_leitura": dict(Counter(s["status_leitura"] for s in ss)),
            "por_status_ata": dict(Counter(s["status_ata"] for s in ss)),
            "votacoes": sum(len(s["votacoes"]) for s in ss),
            "votacoes_nominais": sum(1 for s in ss for v in s["votacoes"] if v["tipo_votacao"] == "nominal"),
            "votacoes_simbolicas": sum(1 for s in ss for v in s["votacoes"] if v["tipo_votacao"] == "simbolica"),
            "votacoes_com_divergencia": sum(1 for s in ss for v in s["votacoes"] if v["houve_divergencia"]),
        }
    return out
