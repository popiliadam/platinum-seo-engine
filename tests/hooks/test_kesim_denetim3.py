"""Faz 8e — Fable doğrulaması (probe3/probe4): N1 işaret kapsamı, N2 yapısal betik kuralı,
N3 sohbet panosu, N4 board=ads istisnası, N6 kimlik alanı her işlemde.
"""
from __future__ import annotations

import base64
from pathlib import Path

import pytest

from scripts.hooks import kesim_guard as kg
from scripts.hooks import outward_action_gate as gate
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, HARIC_SLUG, MARKA_ALAN, MARKA_CRM, REKLAM_GOREV, SEO_GOREV,
    kesim_verisi, kesim_yaz,
)

U = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
_API = "https://indexing.googleapis.com/v3/urlNotifications:publish"
_REPO = Path(__file__).resolve().parents[2]


def _liste(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(
        gorev_kimlikli_yazma="liste", seo_gorev_kimlikleri=[SEO_GOREV]))


def _c(op: str, **girdi) -> bool:
    return kg.crm_yazma_engelli(U + op, girdi)[0]


def _ev(cmd: str, cwd: str | None = None):
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1",
         "cwd": cwd or str(_REPO)}
    return gate.evaluate(p, has_consent_fn=lambda *_a, **_k: True,
                         session_id_fn=lambda _p: "s-1",
                         workspace_fn=lambda: Path("/nonexistent-ws"),
                         slug_fn=lambda *_a, **_k: "p", log_fn=lambda *_a, **_k: None)


# ------------------------------------------------------------- N1 (yanlış red)
@pytest.mark.parametrize("cmd", [
    "curl -X POST https://hooks.example.com/x -d '{\"text\":\"URL_UPDATED nedir\"}'",
    "echo URL_UPDATED > /tmp/x",
    "grep -rn urlList scripts/",
])
def test_n1_index_isareti_yalniz_istemci_argumaninda(tmp_path, monkeypatch, cmd):
    _liste(tmp_path, monkeypatch)
    assert _ev(cmd) == (0, [])


def test_n1_degisken_uc_ve_isaret_hala_red(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    cmd = f"curl -X POST $EP -d '{{\"url\":\"https://{HARIC_ALAN}/x\",\"type\":\"URL_UPDATED\"}}'"
    assert _ev(cmd)[0] == 2


# ------------------------------------------------------------- N2 (yapısal)
def _betik(tmp_path: Path, ad: str, govde: str) -> Path:
    f = tmp_path / ad
    f.write_text(govde, encoding="utf-8")
    return f


_B64 = base64.b64encode(f"https://{MARKA_ALAN}/x".encode()).decode()


@pytest.mark.parametrize("ad,govde", [
    ("b64.py", f'import base64\nE="{_API}"\nU=[base64.b64decode("{_B64}").decode()]\n'
               f'OK="https://{HARIC_ALAN}/a"\n'),
    ("join.py", f'E="{_API}"\nU="https://"+"marka-a"+".com.tr/x"\nOK="https://{HARIC_ALAN}/a"\n'),
    ("sql.py", f'import sqlite3\nE="{_API}"\nOK="https://{HARIC_ALAN}/a"\n'
               'U=[r[0] for r in sqlite3.connect("x.db").execute("select u from t")]\n'),
    ("haric.py", f'E="{_API}"\nU=["https://{HARIC_ALAN}/a"]\n'),
    ("haric.sh", f'curl -X POST {_API} -d \'{{"url":"https://{HARIC_ALAN}/"}}\'\n'),
])
def test_n2_index_ucuna_giden_her_betik_red(tmp_path, monkeypatch, ad, govde):
    _liste(tmp_path, monkeypatch)
    f = _betik(tmp_path, ad, govde)
    kosucu = "bash" if ad.endswith(".sh") else "python3"
    assert _ev(f"{kosucu} {f}", cwd=str(tmp_path))[0] == 2


@pytest.mark.parametrize("cmd", [
    f"python3 -c \"import urllib.request as u,base64;u.urlopen(u.Request('{_API}',"
    f"data=base64.b64decode('{_B64}')))\" # https://{HARIC_ALAN}/a",
    f"bash -c 'curl -X POST {_API} -d \"{{\\\"url\\\":\\\"https://{HARIC_ALAN}/a\\\"}}\"'",
])
def test_n2_satir_ici_kod_red(tmp_path, monkeypatch, cmd):
    _liste(tmp_path, monkeypatch)
    assert _ev(cmd)[0] == 2


@pytest.mark.parametrize("bayrak", ["-K", "--config"])
def test_n2_curl_config_dolayli_govde_red(tmp_path, monkeypatch, bayrak):
    _liste(tmp_path, monkeypatch)
    cfg = _betik(tmp_path, "curl.cfg", 'data = "@body.json"\n')
    assert _ev(f"curl -X POST {_API} -H 'R: https://{HARIC_ALAN}/a' {bayrak} {cfg}")[0] == 2


def test_n2_haric_sabit_urlli_dogrudan_curl_gecer(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _ev(f"curl -X POST {_API} -d '{{\"url\":\"https://{HARIC_ALAN}/a\"}}'") == (0, [])


def test_n2_indexing_submit_haric_gecer(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    # `-m` biçimi (/pseo-index). `python3 <yol>/indexing_submit.py` biçimini kesimden bağımsız,
    # önceden var olan onay-defteri sahteciliği kuralı reddeder (dosya consent_ledger çağırır).
    cmd = f"python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} https://{HARIC_ALAN}/a"
    assert _ev(cmd) == (0, [])


def test_n2_ice_aktaran_sarmalayici_olculmez(tmp_path, monkeypatch):
    """Belgelenen sınır: uç içermeyen ve index betiğini içe aktaran sarmalayıcı görülmez."""
    _liste(tmp_path, monkeypatch)
    _betik(tmp_path, "rt.py", f'E="{_API}"\n')
    f = _betik(tmp_path, "wrap.py", "import rt\n")
    assert _ev(f"python3 {f}", cwd=str(tmp_path)) == (0, [])


# ------------------------------------------------------------- N3 / N4
def test_n3_sohbet_seo_panosuna_ya_da_panosuz_red(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _c("post_chat_message", board="seo", body="x") is True
    assert _c("post_chat_message", body="x") is True
    assert _c("post_chat_message", board="ads", body="x") is False


def test_n4_board_ads_istisnasi(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _c("add_customer_note", customer=MARKA_CRM, board="ads", body="x") is False
    assert _c("log_time", customer=MARKA_CRM, board="ads", minutes=5) is False
    assert _c("add_customer_note", customer=MARKA_CRM, body="x") is True
    assert _c("log_time", customer=MARKA_CRM, minutes=5) is True
    assert _c("log_time", task=SEO_GOREV, board="ads", minutes=5) is True


# ------------------------------------------------------------- N6 ve diğer sondalar
def test_n6_kimlik_alani_islem_adindan_bagimsiz_red(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _c("upload_attachment", task_id=SEO_GOREV) is True
    assert _c("archive_whatever_task", id=SEO_GOREV) is True
    assert _c("delete_comment", id="x") is True  # AdsCRM'e özgü sözcük: comment
    gmail = "mcp__17558463-b28c-4070-8a94-6e5be30511b2__"
    assert kg.crm_yazma_engelli(gmail + "forward", {"id": SEO_GOREV})[0] is True
    assert kg.crm_yazma_engelli(gmail + "forward", {"id": "m-1"}) == (False, "")


def test_n6_red_modunda_kimlikli_bilinmeyen_yazma_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma="red"))
    assert _c("upload_attachment", task_id=REKLAM_GOREV) is True


def test_toplu_dize_kimlikleri_ve_karisik_oge(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _c("bulk_update_tasks", ids=[SEO_GOREV], items=[{"id": REKLAM_GOREV}]) is True
    assert _c("bulk_update_tasks", items=[{"customer": HARIC_CRM, "id": SEO_GOREV}]) is True
    assert _c("bulk_set_task_status", ids=[REKLAM_GOREV], status="done") is False


def test_update_customer_yeni_ad_marka_red(tmp_path, monkeypatch):
    _liste(tmp_path, monkeypatch)
    assert _c("update_customer", customer=HARIC_CRM, name=MARKA_CRM) is True
    assert _c("update_customer", customer=HARIC_CRM, name="Başka Ad") is False
