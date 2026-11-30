"""Faz 8e — scripts/hooks/kesim_guard.py: kesim.json okuma + üç karar fonksiyonu + CLI.

Sözleşme: kesim.json yoksa her şey izinli; varsa SEO markaları reddedilir, hariç
izinli; dosya bozuk/şema dışıysa KAPALI BAŞARISIZLIK (hariç dahil her şey red).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.hooks import kesim_guard as kg
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, HARIC_SLUG, MARKA_ALAN, MARKA_CRM, MARKA_SLUG,
    kesim_verisi, kesim_yaz, kesim_yok,
)

_REPO = Path(__file__).resolve().parents[2]
_CLI = _REPO / "scripts" / "hooks" / "kesim_guard.py"
CRM_UUID = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"


# --------------------------------------------------------------------------- yol
def test_yol_once_ortam_degiskeni(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    assert kg.kesim_yolu() == yol


def test_yol_workspace_kokunden(tmp_path, monkeypatch):
    monkeypatch.delenv("PSEO_KESIM_JSON", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "ev"))
    (tmp_path / "ws" / "shared").mkdir(parents=True)
    hedef = tmp_path / "ws" / "shared" / "kesim.json"
    hedef.write_text(json.dumps(kesim_verisi()), encoding="utf-8")
    monkeypatch.setenv("PSEO_WORKSPACE_ROOT", str(tmp_path / "ws"))
    assert kg.kesim_yolu() == hedef
    assert kg.slug_engelli(MARKA_SLUG)[0] is True


def test_yol_config_dosyasindan(tmp_path, monkeypatch):
    """Ortam değişkeni yoksa ~/.config/pseo/config.json workspace_root'u da bakılır."""
    monkeypatch.delenv("PSEO_KESIM_JSON", raising=False)
    monkeypatch.delenv("PSEO_WORKSPACE_ROOT", raising=False)
    ev = tmp_path / "ev"
    (ev / ".config" / "pseo").mkdir(parents=True)
    ws = tmp_path / "ws2"
    (ws / "shared").mkdir(parents=True)
    (ws / "shared" / "kesim.json").write_text(json.dumps(kesim_verisi()), encoding="utf-8")
    (ev / ".config" / "pseo" / "config.json").write_text(
        json.dumps({"workspace_root": str(ws)}), encoding="utf-8")
    monkeypatch.setenv("HOME", str(ev))
    assert kg.slug_engelli(MARKA_SLUG)[0] is True


# ------------------------------------------------------------------ slug_engelli
def test_slug_marka_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    engelli, neden = kg.slug_engelli(MARKA_SLUG)
    assert engelli is True
    assert MARKA_SLUG in neden and "2026-12-01" in neden


def test_slug_haric_izinli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.slug_engelli(HARIC_SLUG) == (False, "")


def test_slug_listede_olmayan_izinli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.slug_engelli("baska-proje")[0] is False


def test_kesim_yokken_hepsi_izinli(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    assert kg.slug_engelli(MARKA_SLUG) == (False, "")
    assert kg.index_engelli([f"https://{MARKA_ALAN}/a"]) == (False, "")
    assert kg.index_engelli([]) == (False, "")
    assert kg.crm_yazma_engelli(CRM_UUID + "create_task",
                                {"customer": MARKA_CRM, "board": "seo"}) == (False, "")
    assert kg.crm_yazma_engelli(CRM_UUID + "update_task", {"id": "x"}) == (False, "")


@pytest.mark.parametrize("govde", [
    "{bozuk json",
    json.dumps({"surum": 2, "kesim_tarihi": "2026-12-01", "markalar": [], "haric": []}),
    json.dumps({**kesim_verisi(), "kesim_tarihi": "01.12.2026"}),
    json.dumps({**kesim_verisi(), "markalar": [{"slug": "x"}]}),
    json.dumps({**kesim_verisi(), "gorev_kimlikli_yazma": "belki"}),
    json.dumps({**kesim_verisi(), "haric": [MARKA_SLUG]}),  # hem marka hem hariç
    json.dumps([1, 2]),
])
def test_bozuk_kesim_kapali_basarisizlik(tmp_path, monkeypatch, govde):
    kesim_yaz(tmp_path, monkeypatch, govde)
    for engelli, neden in (
        kg.slug_engelli(HARIC_SLUG),
        kg.slug_engelli("baska-proje"),
        kg.index_engelli([f"https://{HARIC_ALAN}/"]),
        kg.crm_yazma_engelli(CRM_UUID + "create_task", {"customer": HARIC_CRM, "board": "ads"}),
    ):
        assert engelli is True
        assert "kesim.json okunamadı" in neden


# ----------------------------------------------------------------- index_engelli
def test_index_marka_alani_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.index_engelli([f"https://{MARKA_ALAN}/sayfa"])[0] is True


@pytest.mark.parametrize("url", [
    f"https://www.{MARKA_ALAN}/sayfa",
    f"https://BLOG.{MARKA_ALAN.upper()}/x",
    f"http://{MARKA_ALAN}:443/",
    f"{MARKA_ALAN}/semasiz",
])
def test_index_alan_varyantlari_engelli(tmp_path, monkeypatch, url):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.index_engelli([url])[0] is True


def test_index_kesimde_www_ile_yazilmis_alan_ciplak_urlyi_kapsar(tmp_path, monkeypatch):
    """kesim.json'da alan 'www.' ile yazılsa da çıplak alan adı reddedilir."""
    veri = kesim_verisi(markalar=[{"slug": MARKA_SLUG, "crm_adlari": [MARKA_CRM],
                                   "alan_adlari": [f"WWW.{MARKA_ALAN}"]}])
    kesim_yaz(tmp_path, monkeypatch, veri)
    assert kg.index_engelli([f"https://{MARKA_ALAN}/"])[0] is True


def test_index_yalniz_haric_alanlar_izinli_digerleri_red(tmp_path, monkeypatch):
    """O3: kesim aktifken index izni YALNIZ hariç alan adlarına (marka benzeri ad da red)."""
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.index_engelli([f"https://kotu{MARKA_ALAN}/x"])[0] is True
    assert kg.index_engelli([f"https://{HARIC_ALAN}/x"])[0] is False
    assert kg.index_engelli([f"https://blog.{HARIC_ALAN}/x", f"https://{HARIC_ALAN}/y"])[0] is False


def test_index_karisik_liste_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.index_engelli([f"https://{HARIC_ALAN}/", f"https://{MARKA_ALAN}/"])[0] is True


def test_index_url_yoksa_kesim_aktifken_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    engelli, neden = kg.index_engelli([])
    assert engelli is True and "URL" in neden


# ------------------------------------------------------------- crm_yazma_engelli
@pytest.mark.parametrize("ad", [
    f"{CRM_UUID}create_task",
    "mcp__claude_ai_AdsCRM__create_task",
    f"{CRM_UUID}create_from_template",
])
def test_crm_olusturma_marka_seo_panosu_engelli(tmp_path, monkeypatch, ad):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(ad, {"customer": MARKA_CRM, "board": "seo"})[0] is True


def test_crm_musteri_adi_turkce_buyuk_kucuk_duyarsiz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    for yazim in ("MARKA A IĞDIR", "marka a ığdır", "Marka A Igdir", "  marka  a iğdır "):
        assert kg.crm_yazma_engelli(CRM_UUID + "create_task",
                                    {"customer": yazim, "board": "seo"})[0] is True, yazim


def test_crm_board_yoksa_marka_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM_UUID + "create_task", {"customer": MARKA_CRM})[0] is True


def test_crm_board_ads_izinli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM_UUID + "create_task",
                                {"customer": MARKA_CRM, "board": "ADS"}) == (False, "")


def test_crm_haric_musteri_izinli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM_UUID + "create_task",
                                {"customer": HARIC_CRM, "board": "seo"}) == (False, "")


def test_crm_musteri_kimligiyle_olusturma_belirsiz_engelli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    kimlik = "0f0e0d0c-0b0a-4999-8888-777766665555"
    assert kg.crm_yazma_engelli(CRM_UUID + "create_task",
                                {"customer": kimlik, "board": "seo"})[0] is True


def test_crm_gorev_kimlikli_varsayilan_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    for op in ("update_task", "set_task_status", "add_comment", "add_check_note",
               "toggle_subtask", "edit_subtasks", "claim_task", "log_time",
               "start_timer", "stop_timer"):
        engelli, neden = kg.crm_yazma_engelli(CRM_UUID + op, {"id": "x"})
        assert engelli is True, op
        assert "gorev_kimlikli_yazma=izin" in neden and "Asistan" in neden


def test_crm_gorev_kimlikli_izin_modu(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma="izin"))
    assert kg.crm_yazma_engelli(CRM_UUID + "update_task", {"id": "x"}) == (False, "")
    # izin modunda bile görevi bir markaya TAŞIMAK reddedilir
    assert kg.crm_yazma_engelli(CRM_UUID + "update_task",
                                {"id": "x", "customer": MARKA_CRM})[0] is True


def test_crm_okuma_ve_yabanci_araclar_dokunulmaz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    for ad in (CRM_UUID + "list_tasks", CRM_UUID + "get_task",
               "mcp__gsc__search_analytics", "mcp__baska__update_task", "Bash"):
        assert kg.crm_yazma_engelli(ad, {"customer": MARKA_CRM}) == (False, ""), ad


def test_crm_ek_sunucu_adlari(tmp_path, monkeypatch):
    """Eklentinin kendi CRM sunucusu (.mcp.json) ek ad olarak verilebilir."""
    kesim_yaz(tmp_path, monkeypatch)
    for ad in ("mcp__crmx__add_task", "mcp__plugin_platinum-seo-engine_crmx__update_task"):
        assert kg.crm_yazma_engelli(ad, {"customer": MARKA_CRM},
                                    ek_sunucular=("crmx",))[0] is True, ad


# -------------------------------------------------------------------------- CLI
def _cli(*args, env_yol: Path) -> subprocess.CompletedProcess:
    import os
    env = {**os.environ, "PSEO_KESIM_JSON": str(env_yol)}
    return subprocess.run([sys.executable, str(_CLI), *args], capture_output=True,
                          text=True, env=env, timeout=30)


def test_cli_marka_cikis_2_turkce_neden(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _cli("kontrol", "--slug", MARKA_SLUG, "--komut", "pseo-refresh", env_yol=yol)
    assert r.returncode == 2
    assert "pseo-refresh" in r.stderr and MARKA_SLUG in r.stderr and "kesim" in r.stderr


def test_cli_haric_cikis_0(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _cli("kontrol", "--slug", HARIC_SLUG, "--komut", "pseo-refresh", env_yol=yol)
    assert r.returncode == 0, r.stderr


def test_cli_kesim_yok_cikis_0(tmp_path, monkeypatch):
    yol = kesim_yok(tmp_path, monkeypatch)
    r = _cli("kontrol", "--slug", MARKA_SLUG, "--komut", "pseo-refresh", env_yol=yol)
    assert r.returncode == 0, r.stderr


def test_cli_bozuk_cikis_2(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch, "{")
    r = _cli("kontrol", "--slug", HARIC_SLUG, "--komut", "pseo-refresh", env_yol=yol)
    assert r.returncode == 2 and "kesim.json okunamadı" in r.stderr


def test_kesim_negatif_pseo_refresh(tmp_path, monkeypatch):
    """NEGATİF 1/4 — /pseo-refresh: komut dosyası ve skill ilk adımda kontrolü çağırır
    ve sahte kesim.json'da marka için çağrı çıkış 2 verir."""
    yol = kesim_yaz(tmp_path, monkeypatch)
    for belge in ("commands/pseo-refresh.md", "skills/ingestion/refresh-audit/SKILL.md"):
        metin = (_REPO / belge).read_text(encoding="utf-8")
        assert "kesim_guard.py" in metin and "--komut pseo-refresh" in metin, belge
        assert "çıkış 2" in metin, belge
    r = _cli("kontrol", "--slug", MARKA_SLUG, "--komut", "pseo-refresh", env_yol=yol)
    assert r.returncode == 2
