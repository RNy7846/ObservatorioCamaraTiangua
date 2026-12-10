from decimal import Decimal

import pytest

from etl.mappings import categorizar_despesa
from etl.normalize import (
    MoneyParseError,
    clean_supplier_name,
    format_documento,
    name_key,
    parse_brl,
    to_cents,
)
from etl.sources.finance import parse_expenses_csv
from tests.conftest import FIX


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1.234,56", Decimal("1234.56")),
        ("R$ 1.234,56", Decimal("1234.56")),
        ("600,00", Decimal("600.00")),
        ("246913.33", Decimal("246913.33")),  # formato real da exportação SIGL
        ("600.0", Decimal("600.0")),  # formato real do export de diárias
        ("600.0000", Decimal("600.0000")),  # formato real do TCE-CE
        ("1.234.567", Decimal("1234567")),
        ("-1.000,50", Decimal("-1000.50")),
        (1500, Decimal("1500")),
    ],
)
def test_parse_brl(raw, expected):
    assert parse_brl(raw) == expected


@pytest.mark.parametrize("raw", ["", None, "abc", "1,2,3", "12.34.56,7", "Outrosnãoseaplica"])
def test_parse_brl_rejeita_lixo(raw):
    with pytest.raises(MoneyParseError):
        parse_brl(raw)


def test_to_cents_arredonda_sem_erro_de_float():
    assert to_cents("0,1") + to_cents("0,2") == 30
    assert to_cents("246913.33") == 24691333
    assert to_cents("1.234,565") == 123457  # ROUND_HALF_UP


def test_documentos_lgpd():
    assert format_documento("29979036000140") == ("29.979.036/0001-40", "cnpj")
    assert format_documento("49.410.635/0001-56") == ("49.410.635/0001-56", "cnpj")
    # CPF já mascarado pela Câmara: preserva a máscara publicada
    assert format_documento("XXX485773XX") == ("***.485.773-**", "cpf")
    # CPF completo nunca é publicado inteiro
    assert format_documento("12345678909") == ("***.456.789-**", "cpf")
    assert format_documento("Outrosnãoseaplica") == (None, None)
    assert format_documento("") == (None, None)


def test_nomes():
    assert clean_supplier_name("  ergo office   comercio  de moveis ltda - epp ") == "ERGO OFFICE COMERCIO DE MOVEIS LTDA - EPP"
    assert name_key("Robério  do Maracujá") == name_key("ROBERIO DO MARACUJA")


def test_categorias_auditaveis():
    assert categorizar_despesa("3.3.90.14.00 - Diárias - civil", "")[0] == "Diárias e Viagens"
    assert categorizar_despesa("Diárias - civil", "")[0] == "Diárias e Viagens"
    assert categorizar_despesa("3.1.90.11.00 - Vencimentos", "")[0] == "Pessoal/Folha"
    assert categorizar_despesa("3.3.90.39.00 - Outros serv.", "LINK DE INTERNET")[0] == "Tecnologia e Comunicação"
    assert categorizar_despesa("4.4.90.51.00 - Obras e instalações", "")[0] == "Manutenção e Obras"
    assert categorizar_despesa("3.3.90.30.00 - Material de consumo", "COMBUSTÍVEIS")[0] == "Materiais/Insumos"


def test_csv_real_de_pagamentos():
    text = (FIX / "despesas_pagamentos.csv").read_text(encoding="utf-8")
    recs, warns = parse_expenses_csv(text, "pagamento", "https://x")
    assert len(recs) == 60 and not warns
    first = recs[0]
    assert first["valor"] == 246913.33 and first["valor_centavos"] == 24691333
    assert first["categoria"] == "Pessoal/Folha"
    assert first["credor"] == "NÃO INFORMADO NA FONTE"
    assert len({r["id"] for r in recs}) == len(recs)
    # nenhum CPF sem máscara pode sair
    for r in recs:
        if r["documento_tipo"] == "cpf":
            assert r["documento"].startswith("***.") and r["documento"].endswith("-**")
