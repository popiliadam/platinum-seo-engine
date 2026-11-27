"""Faz 8e — transaction.py master yazımı kesimden sonra SEO markaları için reddedilir.

/pseo-refresh'in alt skill'leri ve workspace'teki master_done.py
(``T.update(..., writer='done_protocol')``) master'a yalnız bu modülden yazar; kontrol
DOSYAYA HİÇ DOKUNMADAN (kilit, yedek, _state oluşturmadan önce) yapılır.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.excel import transaction
from scripts.excel.transaction import KesimError, TransactionError
from tests._kesim_fixture import HARIC_SLUG, MARKA_SLUG, kesim_yaz, kesim_yok


def _wb(tmp_path: Path, slug: str) -> Path:
    return tmp_path / "projects" / slug / "master.xlsx"


def _row(i: int) -> dict:
    return {"id": f"CW-{i}", "task_or_content": "t", "url": f"/u{i}",
            "date": "2026-10-01", "category": "tech", "note": ""}


def _dokunulmadi(wb_path: Path) -> None:
    assert not wb_path.exists()
    assert not (wb_path.parent / "_state").exists()
    assert not (wb_path.parent / "excel.lock").exists()


def test_kesim_error_transaction_error_alt_sinifi():
    assert issubclass(KesimError, TransactionError)


def test_kesim_negatif_master_done(tmp_path, monkeypatch):
    """NEGATİF 2/4 — master_done yolu: update(writer='done_protocol') reddedilir."""
    kesim_yaz(tmp_path, monkeypatch)
    wb_path = _wb(tmp_path, MARKA_SLUG)
    with pytest.raises(KesimError, match=MARKA_SLUG):
        transaction.update(wb_path, "master_task", {"task_id": "T-0001"},
                           {"status": "DONE"}, MARKA_SLUG, writer="done_protocol")
    _dokunulmadi(wb_path)


@pytest.mark.parametrize("islem", ["write", "append", "replace"])
def test_kesim_marka_satir_yazimi_reddedilir(tmp_path, monkeypatch, islem):
    kesim_yaz(tmp_path, monkeypatch)
    wb_path = _wb(tmp_path, MARKA_SLUG)
    with pytest.raises(KesimError):
        getattr(transaction, islem)(wb_path, "completed_work", [_row(1)], MARKA_SLUG)
    _dokunulmadi(wb_path)


def test_kesim_marka_merge_reddedilir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    wb_path = _wb(tmp_path, MARKA_SLUG)
    with pytest.raises(KesimError):
        transaction.merge(wb_path, "completed_work", lambda rows: rows, MARKA_SLUG)
    _dokunulmadi(wb_path)


def test_kesim_haric_slug_yazar_ve_done_protocol_gecer(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    wb_path = _wb(tmp_path, HARIC_SLUG)
    transaction.append(wb_path, "completed_work", [_row(1)], HARIC_SLUG)
    res = transaction.update(wb_path, "completed_work", {"id": "CW-1"}, {"note": "ok"},
                             HARIC_SLUG, writer="done_protocol")
    assert res.rows_affected == 1


def test_kesim_yokken_marka_yazar(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    wb_path = _wb(tmp_path, MARKA_SLUG)
    assert transaction.append(wb_path, "completed_work", [_row(1)], MARKA_SLUG).rows_affected == 1


def test_bozuk_kesim_haric_slugu_da_reddeder(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, "{bozuk")
    wb_path = _wb(tmp_path, HARIC_SLUG)
    with pytest.raises(KesimError, match="kesim.json okunamadı"):
        transaction.append(wb_path, "completed_work", [_row(1)], HARIC_SLUG)
    _dokunulmadi(wb_path)
