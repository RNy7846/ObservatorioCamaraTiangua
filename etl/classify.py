"""Classificador determinístico de leis e proposições (simbólica × substantiva + temas)."""
from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache

from . import mappings as M
from .normalize import strip_accents


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", strip_accents(s or "").upper()).strip()


@lru_cache(maxsize=None)
def _term_regex(term: str) -> re.Pattern:
    t = re.escape(_norm(term))
    # termos curtos (siglas) exigem palavra inteira; demais casam por prefixo de palavra
    return re.compile(rf"\b{t}\b" if len(term) <= 3 else rf"\b{t}")


_SIMB = [(re.compile(p), motivo) for p, motivo in M.PADROES_SIMBOLICOS]
_EXC = [re.compile(p) for p in M.EXCECOES_SUBSTANTIVAS]
_SUBST_DATA = [re.compile(p) for p in M.SUBSTANTIVO_PREVALECE_SOBRE_DATA]


def temas_da_ementa(ementa: str) -> list[str]:
    txt = _norm(ementa)
    scores: Counter[str] = Counter()
    for tema, termos in M.TEMAS.items():
        for termo in termos:
            if _term_regex(termo).search(txt):
                scores[tema] += 1
    ordem = list(M.TEMAS)
    return [t for t, _ in sorted(scores.items(), key=lambda kv: (-kv[1], ordem.index(kv[0])))]


def classificar(ementa: str, tipo: str = "", classificacao: str = "") -> dict:
    """Retorna {'tipo_impacto', 'motivo', 'tags', 'tema_principal'}.

    Regras, em ordem:
    1. ``Tipo de classificação`` oficial em CLASSIFICACOES_SIMBOLICAS → simbólica.
    2. Tipo ``Moção`` → simbólica.
    3. Padrão simbólico na ementa (denominação, título, medalha, data comemorativa...),
       salvo exceções administrativas (ex.: "altera a denominação do cargo") → simbólica.
    4. Caso contrário → substantiva.
    """
    txt = _norm(ementa)
    cls = _norm(classificacao)
    tp = _norm(tipo)
    motivo = None
    if cls in M.CLASSIFICACOES_SIMBOLICAS:
        motivo = f"classificação oficial: {classificacao.strip()}"
    elif tp in ("MOCAO",):
        motivo = "tipo Moção"
    elif not any(e.search(txt) for e in _EXC):
        for rx, m in _SIMB:
            if rx.search(txt):
                if m == "data comemorativa" and any(x.search(txt) for x in _SUBST_DATA):
                    continue
                motivo = m
                break
    temas = temas_da_ementa(ementa)
    if motivo:
        tags = [M.TEMA_HOMENAGENS] + [t for t in temas if t != M.TEMA_HOMENAGENS][:2]
        return {"tipo_impacto": "simbolica", "motivo": motivo, "tags": tags, "tema_principal": M.TEMA_HOMENAGENS}
    if not temas:
        temas = ["Administração Pública"] if tp.startswith("PROJETO DE RESOLUCAO") else ["Outros temas"]
    return {
        "tipo_impacto": "substantiva",
        "motivo": "sem padrão simbólico",
        "tags": temas[:3],
        "tema_principal": temas[0],
    }


def sigla_tipo(tipo: str) -> str:
    return M.TIPO_PROPOSICAO_SIGLA.get(_norm(tipo), _norm(tipo)[:4] or "OUT")
