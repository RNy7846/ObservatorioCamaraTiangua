"""Mapa auditável de nomes de vereadores.

O portal usa o *nome parlamentar* (ex.: "PI DA MEGA SOM"); as atas em PDF e as
diárias usam o *nome civil* (ex.: "José Maria Cunha de Brito"). O ETL lê o
"Nome Civil" de cada perfil oficial automaticamente. Este arquivo guarda apenas
variantes ortográficas EXTRAS observadas em documentos oficiais, cada uma com a
fonte que a justifica. Nunca adicione um alias por suposição.

O matching é determinístico: igualdade exata da chave normalizada (sem acento,
caixa alta, só letras/dígitos). Nomes não resolvidos são registrados em log e
NÃO são atribuídos a ninguém.
"""
from __future__ import annotations

import logging

from .normalize import name_key

log = logging.getLogger("etl.aliases")

# id do parlamentar no portal → variantes adicionais (com fonte)
ALIASES_EXTRAS: dict[int, list[tuple[str, str]]] = {
    1: [  # CLAUDOHLEDER — nome civil no perfil: JOSÉ CLAUDOHELDER CARDOSO DE VASCONCELOS
        ("JOSÉ CLAUDOHLEDER CARDOSO DE VASCONCELOS", "grafia na biografia do perfil oficial (tests/fixtures/perfil_1.html)"),
    ],
    14: [  # ROBÉRIO DO MARACUJÁ
        ("ROBERIO COSTA ALBUQUERQUE", "export de diárias (tests/fixtures/diarias.json)"),
    ],
    44: [  # RAIMUNDINHO DAS MOTOS — perfil: RAIMUNDO MARTINS DE SOUZA
        ("RAIMUNDO MARTINS DE SOUZA", "ata da sessão 175 e export de diárias (tests/fixtures)"),
    ],
}


class AliasResolver:
    def __init__(self, councilors: list[dict]):
        self.index: dict[str, int] = {}
        self.ambiguous: set[str] = set()
        for c in councilors:
            names = [c.get("nome_parlamentar"), c.get("nome_civil")]
            names += [n for n, _ in ALIASES_EXTRAS.get(c["id"], [])]
            for n in names:
                if n:
                    self._add(name_key(n), c["id"])
        self.unresolved: set[str] = set()

    def _add(self, key: str, cid: int) -> None:
        if key in self.index and self.index[key] != cid:
            self.ambiguous.add(key)
        self.index[key] = cid

    def resolve(self, name: str) -> int | None:
        key = name_key(name)
        if not key or key in self.ambiguous:
            if key:
                self.unresolved.add(name)
            return None
        cid = self.index.get(key)
        if cid is None:
            self.unresolved.add(name)
        return cid

    def log_unresolved(self, contexto: str) -> list[str]:
        items = sorted(self.unresolved)
        if items:
            log.info("[%s] %d nomes não resolvidos (não atribuídos): %s", contexto, len(items), "; ".join(items[:20]))
        self.unresolved = set()
        return items
