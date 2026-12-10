"""Proteção contra sobrescrita de snapshot válido em falhas de rede/coleta."""
import json

import httpx
import pytest

from etl import config, storage
from etl.http import BlockedError, FetchError, PoliteClient
from etl.run import Fonte, coletar
from etl.sources import finance


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    return tmp_path


def _write_prev(data_dir, name, items):
    (data_dir / name).write_text(json.dumps({"items": items}), encoding="utf-8")


def test_falha_nao_sobrescreve_snapshot(data_dir):
    _write_prev(data_dir, "expenses.json", [{"id": i} for i in range(100)])
    r = storage.safe_publish("expenses.json", None)
    assert r.status == "mantido_anterior"
    assert len(json.loads((data_dir / "expenses.json").read_text())["items"]) == 100


def test_lista_vazia_nao_sobrescreve(data_dir):
    _write_prev(data_dir, "contracts.json", [{"id": 1}, {"id": 2}])
    r = storage.safe_publish("contracts.json", {"items": []})
    assert r.status == "mantido_anterior"
    assert len(json.loads((data_dir / "contracts.json").read_text())["items"]) == 2


def test_queda_suspeita_preserva_anterior(data_dir):
    _write_prev(data_dir, "laws.json", [{"id": i} for i in range(300)])
    r = storage.safe_publish("laws.json", {"items": [{"id": 1}] * 40})
    assert r.status == "mantido_anterior"


def test_publica_quando_integro(data_dir):
    _write_prev(data_dir, "laws.json", [{"id": 1}])
    r = storage.safe_publish("laws.json", {"items": [{"id": 1}, {"id": 2}]})
    assert r.status == "ok"
    assert len(json.loads((data_dir / "laws.json").read_text())["items"]) == 2


def test_sem_snapshot_anterior_e_falha_reporta_erro(data_dir):
    assert storage.safe_publish("x.json", None).status == "erro"
    assert not (data_dir / "x.json").exists()


def _client(handler, retries=2):
    return PoliteClient(min_interval=0, max_retries=retries, transport=httpx.MockTransport(handler), sleep=lambda s: None)


def test_falha_de_rede_em_cadeia_preserva_expenses(data_dir):
    """Simula a Câmara fora do ar durante o cron: o ETL não pode apagar dados bons."""
    _write_prev(data_dir, "expenses.json", [{"id": i} for i in range(500)])

    def handler(request):
        raise httpx.ConnectError("conexão recusada", request=request)

    fonte = Fonte("despesas", [])
    with _client(handler) as c:
        res = coletar(fonte, finance.fetch_expenses, c, 2024)
    assert res is None and fonte.status == "erro"
    pub = storage.safe_publish("expenses.json", res)
    assert pub.status == "mantido_anterior"
    assert len(json.loads((data_dir / "expenses.json").read_text())["items"]) == 500


def test_retry_exponencial_em_429():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, text="Too Many Requests")
        return httpx.Response(200, json={"ok": True}, headers={"content-type": "application/json"})

    with _client(handler, retries=4) as c:
        assert c.get("https://camaratiangua.ce.gov.br/x", expect="json").json() == {"ok": True}
    assert calls["n"] == 3


def test_challenge_html_no_lugar_de_csv_e_bloqueio():
    def handler(request):
        return httpx.Response(200, text="<html>Just a moment... cf-chl</html>", headers={"content-type": "text/html"})

    with _client(handler) as c:
        with pytest.raises(BlockedError):
            c.get("https://camaratiangua.ce.gov.br/export", expect="csv")


def test_403_e_bloqueio_sem_retry():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(403)

    with _client(handler, retries=3) as c:
        with pytest.raises(FetchError):
            c.get("https://camaratiangua.ce.gov.br/x")
    assert calls["n"] == 1
