"""Faz 8e — commit sonrası güvenlik incelemesinin 3 ORTA bulgusu.

G1 AdsCRM sunucusunda kapalı başarısızlık: salt okuma izin listesi dışındaki
   bilinmeyen yazma işlemi kesim aktifken reddedilir; toplu işlemde her öğe sınanır.
G2 outward gate: dolaylı gövde / değişkenli URL / çalışma anında URL okuyan betik → red.
G3 indexing_submit: kuyruk birleştikten sonra bütün URL'ler sınanır.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.hooks import kesim_guard as kg
from scripts.hooks import outward_action_gate as gate
from scripts.production import indexing_submit
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, HARIC_SLUG, MARKA_ALAN, MARKA_CRM, REKLAM_GOREV, kesim_verisi,
    kesim_yaz, kesim_yok,
)

CRM = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
ADS = "mcp__claude_ai_AdsCRM__"
_API = "https://indexing.googleapis.com/v3/urlNotifications:publish"


def _izin_modu(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma="izin"))


# ------------------------------------------------------------------------ G1
@pytest.mark.parametrize("op,girdi", [
    ("add_recurring_template", {"customer": HARIC_CRM}),
    ("add_meeting_note", {"customer": HARIC_CRM, "text": "x"}),
    ("reopen_task", {"id": REKLAM_GOREV}),
    ("delete_task", {"id": REKLAM_GOREV}),
    ("delete_customer", {"customer": HARIC_CRM}),
])
@pytest.mark.parametrize("sunucu", [CRM, ADS])
def test_g1_bilinmeyen_crm_yazmasi_red(tmp_path, monkeypatch, sunucu, op, girdi):
    """izin modunda bile, hariç müşteri adı açıkça verilse de bilinmeyen yazma red."""
    _izin_modu(tmp_path, monkeypatch)
    engelli, neden = kg.crm_yazma_engelli(sunucu + op, girdi)
    assert engelli is True and "bilinmeyen" in neden


@pytest.mark.parametrize("op", [
    "list_tasks", "get_task", "get_customer", "list_customers", "search_tasks", "whoami",
    "my_digest", "today_and_overdue", "team_stats", "time_status", "my_time_summary",
    "customer_month_report", "health_check", "board_summary", "get_seo_summary",
])
def test_g1_salt_okuma_izinli(tmp_path, monkeypatch, op):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + op, {"customer": MARKA_CRM}) == (False, "")
    assert kg.crm_yazma_engelli(ADS + op, {}) == (False, "")


@pytest.mark.parametrize("ad", [
    CRM.replace("91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5", "17558463-b28c-4070-8a94-6e5be30511b2")
    + op for op in ("create_draft", "delete_draft", "send_message", "delete_label",
                    "update_label", "forward", "reply")
] + ["mcp__1a59c906-04da-521d-bda7-7f71b9f9e01c__update",
     "mcp__1a59c906-04da-521d-bda7-7f71b9f9e01c__delete",
     "mcp__e9ca979f-388d-4d88-acb3-7d6c8f1e8cd5__trash_file"])
def test_g1_uuid_onekli_crm_disi_araclar_dokunulmaz(tmp_path, monkeypatch, ad):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(ad, {"to": "x@example.com"}) == (False, "")


def test_g1_eklenti_mcp_sunuculari_crm_disi_islem_dokunulmaz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    for ad in ("mcp__gsc__submit_sitemap", "mcp__dataforseo__serp_locations",
               "mcp__dataforseo__kw_data_google_ads_search_volume",
               "mcp__plugin_platinum-seo-engine_dataforseo__backlinks_timeseries_summary",
               "mcp__plugin_platinum-seo-engine_sf__crawl"):
        assert kg.crm_yazma_engelli(ad, {}, ek_sunucular=("gsc", "dataforseo", "sf")) \
            == (False, ""), ad


def test_g1_eklenti_crm_sunucusunda_bilinmeyen_yazma_red(tmp_path, monkeypatch):
    _izin_modu(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli("mcp__crmx__reopen_task", {"id": REKLAM_GOREV},
                                ek_sunucular=("crmx",))[0] is True


def test_g1_toplu_islemde_bir_marka_ogesi_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    girdi = {"tasks": [{"customer": HARIC_CRM, "title": "a"},
                       {"customer": MARKA_CRM, "title": "b", "board": "seo"}]}
    assert kg.crm_yazma_engelli(CRM + "bulk_add_tasks", girdi)[0] is True


def test_g1_toplu_islemde_hepsi_haric_ya_da_ads_gecer(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    girdi = {"tasks": [{"customer": HARIC_CRM, "title": "a"},
                       {"customer": MARKA_CRM, "title": "b", "board": "ads"}]}
    assert kg.crm_yazma_engelli(CRM + "bulk_add_tasks", girdi) == (False, "")


def test_g1_toplu_islemde_oge_yoksa_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "bulk_add_tasks", {"tasks": []})[0] is True


def test_g1_toplu_ust_alandaki_board_ogeye_uygulanir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    girdi = {"board": "ads", "tasks": [{"customer": MARKA_CRM, "title": "b"}]}
    assert kg.crm_yazma_engelli(CRM + "bulk_add_tasks", girdi) == (False, "")


def test_g1_kesim_yokken_bilinmeyen_yazma_gecer(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    assert kg.crm_yazma_engelli(CRM + "delete_task", {"id": REKLAM_GOREV}) == (False, "")


# ------------------------------------------------------------------------ G2
def _degerlendir(cmd: str, cwd: str | None = None):
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1"}
    if cwd:
        p = {**p, "cwd": cwd}
    return gate.evaluate(p, has_consent_fn=lambda *_a, **_k: True,
                         session_id_fn=lambda _p: "s-1",
                         workspace_fn=lambda: Path("/nonexistent-ws"),
                         slug_fn=lambda *_a, **_k: "p", log_fn=lambda *_a, **_k: None)


@pytest.mark.parametrize("bayrak", ["-d", "--data", "--data-binary", "--data-raw"])
def test_g2_dosyadan_govde_haric_icerikle_bile_red(tmp_path, monkeypatch, bayrak):
    kesim_yaz(tmp_path, monkeypatch)
    govde = tmp_path / "govde.json"
    govde.write_text(json.dumps({"url": f"https://{HARIC_ALAN}/a"}), encoding="utf-8")
    assert _degerlendir(f"curl -X POST {_API} {bayrak} @{govde}")[0] == 2


def test_g2_stdin_govde_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    cmd = f"echo '{{\"url\":\"https://{HARIC_ALAN}/a\"}}' | curl -X POST {_API} --data @-"
    assert _degerlendir(cmd)[0] == 2


@pytest.mark.parametrize("cmd", [
    "curl -X POST {api} -d \"{{\\\"url\\\":\\\"$SAYFA\\\"}}\" # https://{h}/a",
    "curl -X POST {api} -d '{{\"url\":\"https://{h}/a\"}}' -d \"$EK\"",
    "curl -X POST $INDEX_API -d '{{\"url\":\"https://{h}/a\",\"type\":\"URL_UPDATED\"}}'",
    "curl -X POST $UC -d '{{\"host\":\"{h}\",\"urlList\":[\"https://{h}/a\"]}}'",
    "curl -X POST {api} -d \"$(cat liste.json)\" # https://{h}/a",
    "curl 'https://www.bing.com/indexnow?url=https://{h}/a&key='$KEY",
])
def test_g2_degiskenli_url_ya_da_govde_red(tmp_path, monkeypatch, cmd):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir(cmd.format(api=_API, h=HARIC_ALAN))[0] == 2


@pytest.mark.parametrize("okuma", [
    "urls = open('liste.txt').read().split()",
    "import json; urls = json.load(open('u.json'))",
    "import sys; urls = sys.argv[1:]",
    "urls = [input()]",
    "import requests; urls = requests.get('https://x/l').json()",
    "from pathlib import Path; urls = Path('u').read_text().split()",
])
def test_g2_calisma_aninda_url_okuyan_betik_red(tmp_path, monkeypatch, okuma):
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "gonder.py"
    betik.write_text(f'API = "{_API}"\nSABIT = "https://{HARIC_ALAN}/a"\n{okuma}\n',
                     encoding="utf-8")
    assert _degerlendir(f"python3 {betik}")[0] == 2


@pytest.mark.parametrize("okuma", ['while read u; do echo "$u"; done < liste', 'U="$1"',
                                   "cat liste.txt"])
def test_g2_calisma_aninda_url_okuyan_kabuk_betigi_red(tmp_path, monkeypatch, okuma):
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "gonder.sh"
    betik.write_text(f'{okuma}\ncurl -X POST {_API} -d \'{{"url":"https://{HARIC_ALAN}/"}}\'\n',
                     encoding="utf-8")
    assert _degerlendir(f"bash {betik}")[0] == 2


def test_g2_sabit_haric_urlli_betik_de_red(tmp_path, monkeypatch):
    """N2 (yapısal) bu turun G2 istisnasını kaldırdı: hariç sabitli betik de red."""
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "gonder.py"
    betik.write_text(f'API = "{_API}"\nURLS = ["https://{HARIC_ALAN}/a", '
                     f'"https://blog.{HARIC_ALAN}/b"]\n', encoding="utf-8")
    assert _degerlendir(f"python3 {betik}")[0] == 2


def test_g2_eklentinin_indexing_submit_modulu_kendi_kontrolune_birakilir(tmp_path, monkeypatch):
    """indexing_submit kuyruk dahil her URL'yi kendisi sınar (G3); gate yalnız komuttaki
    URL'lere bakar: hariç URL geçer, marka URL red."""
    kesim_yaz(tmp_path, monkeypatch)
    repo = Path(__file__).resolve().parents[2]
    cmd = f"python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} https://{{}}/a"
    assert _degerlendir(cmd.format(HARIC_ALAN), cwd=str(repo)) == (0, [])
    assert _degerlendir(cmd.format(MARKA_ALAN), cwd=str(repo))[0] == 2


def test_g2_index_disi_degiskenli_komut_dokunulmaz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir('curl "https://example.com/$YOL" -o x') == (0, [])


# ------------------------------------------------------------------------ G3
def _proje(tmp_path: Path, kuyruk: list[str]) -> Path:
    proje = tmp_path / "projects" / HARIC_SLUG
    (proje / "_state").mkdir(parents=True)
    indexing_submit.queue_path(proje).write_text(json.dumps({"urls": kuyruk}), encoding="utf-8")
    return proje


def _submit(proje: Path, urls: list[str]):
    def fetch(_u):
        raise AssertionError("kesimde hiçbir sayfa çekilmemeli")

    return indexing_submit.submit(urls, project_dir=proje, now=datetime.now(timezone.utc),
                                  fetch=fetch, publish=None, dry_run=True)


def test_g3_kuyrukta_marka_urlsi_varsa_butun_kosu_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    proje = _proje(tmp_path, [f"https://{MARKA_ALAN}/eski"])
    once = indexing_submit.queue_path(proje).read_bytes()
    with pytest.raises(indexing_submit.KesimRed, match=MARKA_ALAN):
        _submit(proje, [f"https://{HARIC_ALAN}/a"])
    assert indexing_submit.queue_path(proje).read_bytes() == once
    assert not indexing_submit.reports_dir(proje).exists()


def test_g3_main_kuyruk_reddinde_cikis_2(tmp_path, monkeypatch, capsys):
    kesim_yaz(tmp_path, monkeypatch)
    proje = _proje(tmp_path, [f"https://{MARKA_ALAN}/eski"])
    monkeypatch.setattr(indexing_submit, "_project_dir", lambda _s: proje)
    assert indexing_submit.main(["submit", HARIC_SLUG, f"https://{HARIC_ALAN}/a", "--dry-run"]) == 2
    assert "kesim" in capsys.readouterr().err.lower()


def test_g3_kuyruk_ve_arguman_haricse_kesim_gecilir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    proje = _proje(tmp_path, [f"https://{HARIC_ALAN}/eski"])

    def fetch(_u):
        return 200, "<html><head></head><body>x</body></html>", {}

    sonuc = indexing_submit.submit([f"https://{HARIC_ALAN}/a"], project_dir=proje,
                                   now=datetime.now(timezone.utc), fetch=fetch, publish=None,
                                   dry_run=True)
    assert len(sonuc.report["results"]) == 2
