"""Gravação segura dos snapshots JSON.

Regra de segurança: uma falha temporária de coleta NUNCA substitui um snapshot
válido por um arquivo vazio ou truncado. O snapshot anterior é preservado e o
problema é registrado no metadata.json.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import config

log = logging.getLogger("etl.storage")

MAX_QUEDA_RELATIVA = 0.5  # queda > 50% no nº de registros é tratada como coleta suspeita


@dataclass
class PublishResult:
    arquivo: str
    status: str  # "ok" | "mantido_anterior" | "erro"
    registros: int
    mensagem: str = ""


def data_path(name: str, data_dir: Path | None = None) -> Path:
    return (data_dir or config.DATA_DIR) / name


def count_records(data) -> int:
    if data is None:
        return 0
    if isinstance(data, list):
        return len(data)
    if isinstance(data, dict):
        for key in ("items", "sessoes", "vereadores"):
            if isinstance(data.get(key), list):
                return len(data[key])
        return len(data)
    return 0


def load_json(path: Path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        log.error("Snapshot corrompido em %s: %s", path, exc)
        return None


def write_json_atomic(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name, suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=None, separators=(",", ":"), sort_keys=False)
            f.write("\n")
        # valida o que foi escrito antes de substituir
        with open(tmp, encoding="utf-8") as f:
            json.load(f)
        # No Windows, substituir um arquivo que outro processo está lendo (servidor local, outro script) falha
        # com PermissionError por um instante: tenta de novo antes de desistir.
        for tentativa in range(10):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if tentativa == 9:
                    raise
                time.sleep(0.2 * (tentativa + 1))
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def safe_publish(
    name: str,
    data,
    *,
    min_records: int = 1,
    data_dir: Path | None = None,
    allow_drop: bool = False,
) -> PublishResult:
    """Publica ``data`` em ``name`` somente se for um snapshot íntegro.

    - ``data is None`` (coleta falhou) → mantém anterior.
    - menos que ``min_records`` registros → mantém anterior.
    - queda > 50% em relação ao snapshot anterior (sem ``allow_drop``) → mantém anterior.
    """
    path = data_path(name, data_dir)
    previous = load_json(path)
    prev_n = count_records(previous)
    new_n = count_records(data)

    if data is None:
        msg = "coleta falhou; snapshot anterior preservado" if previous is not None else "coleta falhou; sem snapshot anterior"
        log.warning("%s: %s", name, msg)
        return PublishResult(name, "mantido_anterior" if previous is not None else "erro", prev_n, msg)
    if new_n < min_records:
        msg = f"apenas {new_n} registros (mínimo {min_records}); snapshot anterior preservado"
        log.warning("%s: %s", name, msg)
        return PublishResult(name, "mantido_anterior" if previous is not None else "erro", prev_n, msg)
    if previous is not None and not allow_drop and prev_n > 0 and new_n < prev_n * (1 - MAX_QUEDA_RELATIVA):
        msg = f"queda suspeita de {prev_n} para {new_n} registros; snapshot anterior preservado"
        log.warning("%s: %s", name, msg)
        return PublishResult(name, "mantido_anterior", prev_n, msg)

    write_json_atomic(path, data)
    return PublishResult(name, "ok", new_n)
