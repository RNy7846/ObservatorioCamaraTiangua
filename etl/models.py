"""Modelos Pydantic: validam cada registro antes de entrar nos JSONs publicados."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .mappings import MACROCATEGORIAS
from .normalize import to_cents

Impacto = Literal["simbolica", "substantiva"]


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Money(_Base):
    """Valor monetário validado: aceita '1.234,56' ou '1234.56' e guarda centavos."""

    centavos: int

    @classmethod
    def parse(cls, raw) -> "Money":
        return cls(centavos=to_cents(raw))

    @property
    def reais(self) -> float:
        return round(self.centavos / 100, 2)


class Expense(_Base):
    id: str
    etapa: Literal["empenho", "liquidacao", "pagamento"]
    data: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    ano: int
    mes: int = Field(ge=1, le=12)
    numero: str
    processo: str = ""
    natureza: str
    elemento: str = ""
    credor: str
    documento: Optional[str] = None
    documento_tipo: Optional[Literal["cpf", "cnpj"]] = None
    objeto: str
    fonte_recurso: str = ""
    valor: float
    valor_centavos: int
    categoria: str
    regra_categoria: str
    url_fonte: str

    @field_validator("categoria")
    @classmethod
    def _cat(cls, v):
        if v not in MACROCATEGORIAS:
            raise ValueError(f"categoria desconhecida: {v}")
        return v

    @model_validator(mode="after")
    def _coerente(self):
        if round(self.valor_centavos / 100, 2) != self.valor:
            raise ValueError("valor e valor_centavos divergentes")
        return self


class Contract(_Base):
    id: str
    numero: str
    data: Optional[str]
    ano: Optional[int]
    vigencia_inicio: Optional[str]
    vigencia_fim: Optional[str]
    vigente: bool
    fornecedor: str
    documento: Optional[str]
    documento_tipo: Optional[Literal["cpf", "cnpj"]] = None
    objeto: str
    modalidade: str
    licitacao: str
    processo: str
    aditivos: int = Field(ge=0)
    valor_original: float
    valor_atualizado: float
    url: str
    url_tipo: Literal["detalhe", "consulta"]


class Law(_Base):
    id: str
    tipo: str
    tipo_codigo: str
    numero: str
    ano: int
    data: Optional[str]
    ementa: str
    tipo_impacto: Impacto
    motivo_classificacao: str
    tags: list[str]
    tema_principal: str
    url: str
    url_tipo: Literal["detalhe", "consulta"]


class Proposition(_Base):
    id: str
    tipo: str
    sigla: str
    classificacao: str
    numero: str
    ano: int
    data: Optional[str]
    autor: str
    vereador_id: Optional[int]
    ementa: str
    em_tramitacao: bool
    tipo_impacto: Impacto
    motivo_classificacao: str
    tags: list[str]
    tema_principal: str
    url: str
    url_tipo: Literal["detalhe", "consulta"]
