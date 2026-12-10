"""Normalização de moeda, datas, nomes e documentos (CPF/CNPJ) — LGPD-safe."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_SPACES = re.compile(r"\s+")


class MoneyParseError(ValueError):
    pass


def parse_brl(value) -> Decimal:
    """Converte valores monetários publicados para Decimal.

    Aceita os formatos encontrados nas fontes reais:
    - exportações SIGL: ``246913.33`` / ``600.0`` (ponto decimal, sem milhar)
    - interface/HTML: ``1.234,56`` / ``R$ 1.234,56`` / ``600,00``
    - TCE-CE: ``600.0000``
    Rejeita textos não numéricos (levanta MoneyParseError) para nunca virar 0 silenciosamente.
    """
    if value is None:
        raise MoneyParseError("valor ausente")
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    s = str(value).strip().replace("R$", "").replace(" ", "").replace(" ", "")
    if not s:
        raise MoneyParseError("valor vazio")
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("()-+")
    if "," in s:
        # padrão brasileiro: ponto = milhar, vírgula = decimal
        if not re.fullmatch(r"\d{1,3}(\.\d{3})*(,\d+)?|\d+(,\d+)?", s):
            raise MoneyParseError(f"formato BRL inválido: {value!r}")
        s = s.replace(".", "").replace(",", ".")
    else:
        if re.fullmatch(r"\d{1,3}(\.\d{3}){2,}", s):
            # 1.234.567 sem decimais (milhar com pontos)
            s = s.replace(".", "")
        elif not re.fullmatch(r"\d+(\.\d+)?", s):
            raise MoneyParseError(f"formato numérico inválido: {value!r}")
    try:
        d = Decimal(s)
    except InvalidOperation as exc:  # pragma: no cover - regex já filtra
        raise MoneyParseError(str(exc)) from exc
    return -d if neg else d


def to_cents(value) -> int:
    """Valor monetário → centavos inteiros (arredondamento bancário comercial)."""
    d = parse_brl(value)
    return int((d * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_float(cents: int) -> float:
    return round(cents / 100, 2)


def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    s = str(value).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def clean_text(value) -> str:
    """Remove quebras/espaços duplicados (ementas e objetos vêm com CRLF no meio)."""
    if value is None:
        return ""
    return _SPACES.sub(" ", str(value).replace(" ", " ")).strip()


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def name_key(value) -> str:
    """Chave determinística para comparar nomes: sem acento, caixa alta, só letras/dígitos."""
    s = strip_accents(clean_text(value)).upper()
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return _SPACES.sub(" ", s).strip()


def clean_supplier_name(value) -> str:
    """Padroniza nome de credor/fornecedor preservando a grafia oficial (acentos)."""
    s = clean_text(value).upper()
    s = re.sub(r"\s*-\s*", " - ", s)
    s = re.sub(r"\s*&\s*", " & ", s)
    s = s.rstrip(" .;,")
    return _SPACES.sub(" ", s)


def format_documento(value) -> tuple[str | None, str | None]:
    """Retorna (documento_publicável, tipo) preservando a máscara oficial.

    - CNPJ (pessoa jurídica) é público: formata ``00.000.000/0000-00``.
    - CPF já mascarado pela Câmara (``XXX485773XX``) vira ``***.485.773-**``.
    - CPF completo (não deveria ocorrer) é mascarado aqui — nunca publicamos CPF inteiro.
    - Textos como ``Outrosnãoseaplica`` viram None.
    """
    s = clean_text(value)
    if not s:
        return None, None
    digits = re.sub(r"\D", "", s)
    if re.fullmatch(r"X{3}\d{6}X{2}", s, flags=re.I):
        mid = s[3:9]
        return f"***.{mid[:3]}.{mid[3:]}-**", "cpf"
    if "*" in s and len(re.sub(r"[^\d*]", "", s)) == 11:
        return s, "cpf"
    if len(digits) == 14 and not re.search(r"[A-Za-z]", s):
        d = digits
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}", "cnpj"
    if len(digits) == 11 and not re.search(r"[A-Za-z]", s):
        return f"***.{digits[3:6]}.{digits[6:9]}-**", "cpf"
    return None, None
