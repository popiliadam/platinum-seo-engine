"""Faz 8e — bağımsız denetim düzeltmeleri (Y1, Y2, O1–O4, DÜŞÜK).

Her test bir denetim maddesini adıyla taşır.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.excel import transaction
from scripts.excel.transaction import KesimError
from scripts.hooks import kesim_guard as kg
from scripts.hooks import outward_action_gate as gate
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, HARIC_SLUG, MARKA_ALAN, MARKA_CRM, MARKA_SLUG, REKLAM_GOREV,
    SEO_GOREV, kesim_verisi, kesim_yaz, kesim_yok,
)

_REPO = Path(__file__).resolve().parents[2]
CRM = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
_API = "https://indexing.googleapis.com/v3/urlNotifications:publish"


def _degerlendir(cmd: str, cwd: str | None = None):
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1"}
    if cwd:
        p = {**p, "cwd": cwd}
    return gate.evaluate(p, has_consent_fn=lambda *_a, **_k: True,
                         session_id_fn=lambda _p: "s-1",
                         workspace_fn=lambda: Path("/nonexistent-ws"),
                         slug_fn=lambda *_a, **_k: "p", log_fn=lambda *_a, **_k: None)


# ----------------------------------------------------------------------- Y1
def test_y1_create_recurring_template_marka_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "create_recurring_template",
                                {"customer": MARKA_CRM, "board": "seo"})[0] is True


def test_y1_create_recurring_template_all_ads_disi_red_ads_izinli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "create_recurring_template",
                                {"customer": "all", "board": "seo"})[0] is True
    assert kg.crm_yazma_engelli(CRM + "create_recurring_template", {"customer": "ALL"})[0] is True
    assert kg.crm_yazma_engelli(CRM + "create_recurring_template",
                                {"customer": "all", "board": "ads"}) == (False, "")


def test_y1_update_recurring_template_gorev_kimlikli(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "update_recurring_template", {"id": SEO_GOREV})[0] is True


# ----------------------------------------------------------------------- Y2
def test_y2_gorev_kimlikli_alan_zorunlu(tmp_path, monkeypatch):
    veri = kesim_verisi()
    veri.pop("gorev_kimlikli_yazma")
    kesim_yaz(tmp_path, monkeypatch, veri)
    engelli, neden = kg.slug_engelli(HARIC_SLUG)
    assert engelli is True and "kesim.json okunamadı" in neden


@pytest.mark.parametrize("liste", [None, [], ["bu-uuid-degil"]])
def test_y2_liste_modu_bos_ya_da_gecersiz_liste_kapali(tmp_path, monkeypatch, liste):
    veri = kesim_verisi(gorev_kimlikli_yazma="liste")
    if liste is not None:
        veri = {**veri, "seo_gorev_kimlikleri": liste}
    kesim_yaz(tmp_path, monkeypatch, veri)
    assert kg.crm_yazma_engelli(CRM + "add_comment", {"id": REKLAM_GOREV})[0] is True
    assert "kesim.json okunamadı" in kg.slug_engelli(HARIC_SLUG)[1]


def _liste_modu(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(
        gorev_kimlikli_yazma="liste", seo_gorev_kimlikleri=[SEO_GOREV.upper()]))


@pytest.mark.parametrize("op", ["set_task_status", "add_comment"])
def test_y2_liste_modu_reklam_ve_haric_gorevi_gecer(tmp_path, monkeypatch, op):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + op, {"id": REKLAM_GOREV, "status": "done"}) == (False, "")


@pytest.mark.parametrize("op", ["set_task_status", "add_comment", "update_recurring_template"])
def test_y2_liste_modu_seo_gorevi_red(tmp_path, monkeypatch, op):
    _liste_modu(tmp_path, monkeypatch)
    engelli, neden = kg.crm_yazma_engelli(CRM + op, {"id": SEO_GOREV})
    assert engelli is True
    # Fable N6: SEO kimliği her işlemde önce sınanır → neden kimliği adlandırır
    # (update_recurring_template'in "hep red" kuralı test_n1_..._hep_red'de, reklam kimliğiyle).
    assert SEO_GOREV in neden


def test_y2_liste_modu_kimliksiz_istek_red(tmp_path, monkeypatch):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "add_comment", {"text": "x"})[0] is True


def test_y2_kanca_surecinde_liste_modu(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch, kesim_verisi(
        gorev_kimlikli_yazma="liste", seo_gorev_kimlikleri=[SEO_GOREV]))
    env = {**os.environ, "PSEO_KESIM_JSON": str(yol)}
    hook = _REPO / "scripts" / "hooks" / "kesim_gate.py"
    for kimlik, beklenen in ((SEO_GOREV, 2), (REKLAM_GOREV, 0)):
        r = subprocess.run([sys.executable, str(hook)], input=json.dumps(
            {"tool_name": CRM + "set_task_status", "tool_input": {"id": kimlik}}),
            capture_output=True, text=True, env=env, timeout=30)
        assert r.returncode == beklenen, (kimlik, r.stderr)


# ----------------------------------------------------------------------- O1
def test_o1_slug_buyuk_kucuk_harf_duyarsiz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.slug_engelli("Marka-A-TR")[0] is True
    assert kg.slug_engelli("ORNEK-HARIC")[0] is False


def test_o1_transaction_yol_klasoru_de_sorulur(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    wb = tmp_path / "projects" / MARKA_SLUG / "master.xlsx"
    row = {"id": "CW-1", "task_or_content": "t", "url": "/u", "date": "2026-10-01",
           "category": "tech", "note": ""}
    with pytest.raises(KesimError):
        transaction.append(wb, "completed_work", [row], HARIC_SLUG)
    with pytest.raises(KesimError):
        transaction.update(wb, "completed_work", {"id": "CW-1"}, {"note": "x"}, HARIC_SLUG)
    assert not wb.parent.exists()


def test_o1_transaction_slug_buyuk_harfle_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    wb = tmp_path / "projects" / "baska" / "master.xlsx"
    with pytest.raises(KesimError):
        transaction.merge(wb, "completed_work", lambda r: r, "Marka-A-TR")


# ----------------------------------------------------------------------- O2
def test_o2_bilinmeyen_ust_alanlar_kabul(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(
        k22_onay={"soz": "x", "tarih": "2026-12-01"}, adim_isaretleri=["a", "b"]))
    assert kg.slug_engelli(MARKA_SLUG)[0] is True
    assert kg.slug_engelli(HARIC_SLUG) == (False, "")


def test_o2_zorunlu_alan_turu_hala_denetlenir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(haric="tek-metin", ekstra=1))
    assert "kesim.json okunamadı" in kg.slug_engelli(HARIC_SLUG)[1]


# ----------------------------------------------------------------------- O3
def test_o3_haric_olmayan_kontrol_urlsi_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    cmd = f"curl -X POST {_API} -d '{{\"url\":\"https://example.com/kontrol\"}}'"
    assert _degerlendir(cmd)[0] == 2


def test_o3_haric_ve_marka_disi_karisik_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    cmd = (f"curl -X POST {_API} -d '{{\"url\":\"https://{HARIC_ALAN}/a\"}}' "
           f"-d '{{\"url\":\"https://example.com/b\"}}'")
    assert _degerlendir(cmd)[0] == 2


def test_o3_cd_sonrasi_goreli_betik(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    alt = tmp_path / "betikler"
    alt.mkdir()
    (alt / "gonder.py").write_text(f'U="{_API}"\nP="https://{MARKA_ALAN}/x"\n', encoding="utf-8")
    assert _degerlendir(f"cd {alt} && python3 gonder.py", cwd=str(tmp_path))[0] == 2


@pytest.mark.parametrize("bicim", ["python3 - < {f}", "cat {f} | python3", "python3 < {f}"])
def test_o3_stdin_ile_verilen_betik(tmp_path, monkeypatch, bicim):
    kesim_yaz(tmp_path, monkeypatch)
    f = tmp_path / "gonder.py"
    f.write_text(f'U="{_API}"\nP="https://{MARKA_ALAN}/x"\n', encoding="utf-8")
    assert _degerlendir(bicim.format(f=f), cwd=str(tmp_path))[0] == 2


@pytest.mark.parametrize("uc", [
    "https://www.bing.com/indexnow?url=https://{m}/a&key=k",
    "https://yandex.com/indexnow?url=https://{m}/a&key=k",
    "https://api.indexnow.org/indexnow?url=https://{m}/a&key=k",
    "https://www.google.com/ping?sitemap=https://{m}/sitemap.xml",
    "https://www.google.com/ping?sitemap=https%3A%2F%2F{m}%2Fsitemap.xml",
])
def test_o3_indexnow_ve_google_ping_index_sayilir(tmp_path, monkeypatch, uc):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir(f"curl '{uc.format(m=MARKA_ALAN)}'")[0] == 2


def test_o3_google_ping_haric_alanla_gecer(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir(f"curl 'https://www.google.com/ping?sitemap=https://{HARIC_ALAN}/s.xml'") \
        == (0, [])


def test_o3_yuzde_kodlu_haric_sitemap_cozulup_gecer(tmp_path, monkeypatch):
    """Yüzde-kodlu iç URL çözülmezse sayfa URL'si bulunamaz ve hariç alan da reddedilirdi."""
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir("curl 'https://www.google.com/ping?sitemap=https%3A%2F%2F"
                        f"{HARIC_ALAN}%2Fs.xml'") == (0, [])


# ----------------------------------------------------------------------- O4
@pytest.mark.parametrize("ad", [
    "mcp__claude_ai_Ads_CRM__create_task", "mcp__adscrm__create_task",
    "mcp__91E52937-A3DC-4D6C-8183-C4D5EE4BB0B5__create_task", "mcp__herhangi__create_task",
    "mcp__plugin_x_baska__create_from_template",
])
def test_o4_olusturma_sunucu_adindan_bagimsiz(tmp_path, monkeypatch, ad):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(ad, {"customer": MARKA_CRM, "board": "seo"})[0] is True
    assert kg.crm_yazma_engelli(ad, {"customer": HARIC_CRM, "board": "seo"}) == (False, "")


@pytest.mark.parametrize("ad", ["mcp__claude_ai_Ads_CRM__update_task", "mcp__adscrm__update_task",
                                "mcp__91E52937-A3DC-4D6C-8183-C4D5EE4BB0B5__update_task"])
def test_o4_crm_ad_varyantlari_gorev_kimlikli(tmp_path, monkeypatch, ad):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(ad, {"id": SEO_GOREV})[0] is True


def test_o4_crm_olmayan_sunucuda_musterisiz_olusturma_dokunulmaz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli("mcp__baska_araci__create_task", {"title": "x"}) == (False, "")


# ------------------------------------------------------------------- DÜŞÜK
def test_dusuk_ortam_yolu_yoksa_workspace_varsayilanina_bakar(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    (tmp_path / "ws" / "shared").mkdir(parents=True)
    (tmp_path / "ws" / "shared" / "kesim.json").write_text(json.dumps(kesim_verisi()),
                                                          encoding="utf-8")
    monkeypatch.setenv("PSEO_WORKSPACE_ROOT", str(tmp_path / "ws"))
    assert kg.slug_engelli(MARKA_SLUG)[0] is True


def _kopuk_kanca(tmp_path: Path) -> Path:
    kok = tmp_path / "kopuk"
    (kok / "scripts" / "hooks").mkdir(parents=True)
    shutil.copy(_REPO / "scripts" / "hooks" / "kesim_gate.py", kok / "scripts" / "hooks")
    return kok


def test_dusuk_kanca_ice_aktarma_hatasi_kesim_varken_red(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    kok = _kopuk_kanca(tmp_path)
    env = {**os.environ, "PSEO_KESIM_JSON": str(yol), "CLAUDE_PLUGIN_ROOT": str(kok)}
    r = subprocess.run([sys.executable, str(kok / "scripts" / "hooks" / "kesim_gate.py")],
                       input="{}", capture_output=True, text=True, env=env, cwd=kok, timeout=30)
    assert r.returncode == 2 and "kesim" in r.stderr.lower()


def test_dusuk_kanca_ice_aktarma_hatasi_kesim_yokken_gecer(tmp_path, monkeypatch):
    yol = kesim_yok(tmp_path, monkeypatch)
    kok = _kopuk_kanca(tmp_path)
    env = {**os.environ, "PSEO_KESIM_JSON": str(yol), "CLAUDE_PLUGIN_ROOT": str(kok)}
    r = subprocess.run([sys.executable, str(kok / "scripts" / "hooks" / "kesim_gate.py")],
                       input="{}", capture_output=True, text=True, env=env, cwd=kok, timeout=30)
    assert r.returncode == 0, r.stderr


# ------------------------------------------------- doğrulama turu (N1–N3, N5)
@pytest.mark.parametrize("op,girdi", [
    ("log_time", {"task": REKLAM_GOREV, "minutes": 30}),
    ("start_timer", {"task": REKLAM_GOREV}),
    ("log_time", {"customer": HARIC_CRM, "minutes": 30}),
    ("stop_timer", {}),
])
def test_n1_liste_modu_gercek_sema_gecer(tmp_path, monkeypatch, op, girdi):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + op, girdi) == (False, "")


@pytest.mark.parametrize("op,girdi", [
    ("log_time", {"task": SEO_GOREV, "minutes": 30}),
    ("start_timer", {"task": SEO_GOREV}),
    ("log_time", {"customer": MARKA_CRM, "minutes": 30}),
])
def test_n1_liste_modu_seo_gorevi_ya_da_marka_musterisi_red(tmp_path, monkeypatch, op, girdi):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + op, girdi)[0] is True


def test_n1_liste_modu_update_recurring_template_hep_red(tmp_path, monkeypatch):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "update_recurring_template", {"id": REKLAM_GOREV})[0] is True


@pytest.mark.parametrize("girdi", [
    {"id": REKLAM_GOREV, "task_id": SEO_GOREV},
    {"task_id": REKLAM_GOREV, "task": SEO_GOREV},
    {"task": REKLAM_GOREV, "id": SEO_GOREV},
])
def test_n2_cift_alanla_atlatma_red(tmp_path, monkeypatch, girdi):
    _liste_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "add_comment", girdi)[0] is True


@pytest.mark.parametrize("musteri", ["0f0e0d0c-0b0a-4999-8888-777766665555", "all"])
def test_n3_crm_disi_sunucuda_uuid_ve_all_kurali_yok(tmp_path, monkeypatch, musteri):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli("mcp__baska_araci__create_task",
                                {"customer": musteri}) == (False, "")
    assert kg.crm_yazma_engelli(CRM + "create_task", {"customer": musteri})[0] is True


def test_n5_conftest_yalitimi_gercek_kesimi_gizler():
    """conftest autouse: HOME geçici, kesim/workspace ortam değişkenleri yok."""
    assert os.environ.get("PSEO_KESIM_JSON") is None
    assert os.environ.get("PSEO_WORKSPACE_ROOT") is None
    assert kg.kesim_yolu() is None
    import tempfile
    assert Path.home().resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
