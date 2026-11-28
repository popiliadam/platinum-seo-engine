"""Faz 8e — Süleyman kararı (28 Kas): kesimde reklam ve hariç müşteri işleri etkilenmez.

* SEO-DIŞI YAZMA izin listesi (reklam, zaman, sohbet/bildirim) her modda geçer.
* Müşteri düzeyi yazmalar: marka müşterisi ya da belirsiz (UUID/yok) → red; hariç ya
  da marka dışı açık adla geçer; map_gsc_site her zaman red (SEO).
* Zamanlayıcı / log_time görev kimlikli kurala bağlı kalır.
"""
from __future__ import annotations

import pytest

from scripts.hooks import kesim_guard as kg
from tests._kesim_fixture import (
    HARIC_CRM, MARKA_CRM, REKLAM_GOREV, SEO_GOREV, kesim_verisi, kesim_yaz,
)

CRM = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
ADS = "mcp__claude_ai_AdsCRM__"
UUID = "0f0e0d0c-0b0a-4999-8888-777766665555"
REKLAM_OPS = ["set_ad_budget", "record_ad_metrics", "record_meta_policy",
              "set_ad_alert_assignee", "map_ad_account", "clock_in", "clock_out",
              "mark_notifications_read", "set_notification_prefs"]  # post_chat_message: N3


def _mod(tmp_path, monkeypatch, mod: str) -> None:
    ek = {"seo_gorev_kimlikleri": [SEO_GOREV]} if mod == "liste" else {}
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma=mod, **ek))


@pytest.mark.parametrize("mod", ["liste", "red", "izin"])
@pytest.mark.parametrize("op", REKLAM_OPS)
@pytest.mark.parametrize("sunucu", [CRM, ADS])
def test_seo_disi_yazma_her_modda_gecer(tmp_path, monkeypatch, sunucu, op, mod):
    _mod(tmp_path, monkeypatch, mod)
    assert kg.crm_yazma_engelli(sunucu + op, {"customer": MARKA_CRM, "amount": 1}) == (False, "")


@pytest.mark.parametrize("mod", ["liste", "red", "izin"])
def test_map_gsc_site_her_zaman_red(tmp_path, monkeypatch, mod):
    _mod(tmp_path, monkeypatch, mod)
    engelli, neden = kg.crm_yazma_engelli(CRM + "map_gsc_site", {"customer": HARIC_CRM})
    assert engelli is True and "SEO yazımı" in neden  # açık kural, bilinmeyen-yazma değil


@pytest.mark.parametrize("op", ["create_customer", "update_customer", "set_customer_active",
                                "add_customer_note"])
@pytest.mark.parametrize("girdi", [{"customer": MARKA_CRM}, {"id": UUID}, {"customer": UUID},
                                   {}, {"name": "MARKA A IĞDIR"}])
def test_musteri_duzeyi_marka_ya_da_belirsiz_red(tmp_path, monkeypatch, op, girdi):
    _mod(tmp_path, monkeypatch, "izin")
    assert kg.crm_yazma_engelli(CRM + op, girdi)[0] is True


@pytest.mark.parametrize("op", ["create_customer", "update_customer", "set_customer_active",
                                "add_customer_note"])
@pytest.mark.parametrize("girdi", [{"customer": HARIC_CRM},
                                   {"customer": "Başka Ltd", "note": "x"}])
def test_musteri_duzeyi_haric_ya_da_marka_disi_gecer(tmp_path, monkeypatch, op, girdi):
    _mod(tmp_path, monkeypatch, "red")
    assert kg.crm_yazma_engelli(CRM + op, girdi) == (False, "")


def test_musteri_duzeyi_name_yalniz_create_customerda_hedef(tmp_path, monkeypatch):
    """Tur 5 #1: `name` yeni ad alanıdır; yalnız create_customer'da oluşturulan kaydın adı."""
    _mod(tmp_path, monkeypatch, "red")
    assert kg.crm_yazma_engelli(CRM + "create_customer", {"name": "Yeni Müşteri"}) == (False, "")
    assert kg.crm_yazma_engelli(CRM + "update_customer", {"name": "Yeni Müşteri"})[0] is True


def test_update_customer_uuid_kimlik_red(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "liste")
    assert kg.crm_yazma_engelli(CRM + "update_customer", {"id": UUID, "phone": "1"})[0] is True


def test_add_customer_note_haric_gecer(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "liste")
    assert kg.crm_yazma_engelli(CRM + "add_customer_note",
                                {"customer": HARIC_CRM, "note": "x"}) == (False, "")


@pytest.mark.parametrize("op", ["start_timer", "log_time"])
def test_zamanlayici_gorev_kimlikli_kurala_bagli(tmp_path, monkeypatch, op):
    _mod(tmp_path, monkeypatch, "liste")
    assert kg.crm_yazma_engelli(CRM + op, {"task": SEO_GOREV})[0] is True
    assert kg.crm_yazma_engelli(CRM + op, {"task": REKLAM_GOREV}) == (False, "")
    assert kg.crm_yazma_engelli(CRM + "stop_timer", {}) == (False, "")


def test_bilinmeyen_yazma_hala_red(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "izin")
    assert kg.crm_yazma_engelli(CRM + "delete_customer", {"customer": HARIC_CRM})[0] is True
