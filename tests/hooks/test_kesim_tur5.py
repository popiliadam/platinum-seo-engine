"""Faz 8e — tur 5 (Süleyman "Evet, kapat"): güvenlik inc. #1–#3 + Fable K1/K2 (probe5).

#1 müşteri düzeyi: customer/customer_name/id her biri sınanır; UUID/all/marka/çelişki → red;
   `name` yeni ad alanıdır (yalnız "yeni ad marka mı"), hedef kimlik yerine geçmez.
#2 toplu: kimlikli öğeye görev kimlikli kural; müşterisi de varsa ayrıca müşteri kararı.
#3 kapı: kesimde index içeren komutta baştaki komut yorumlayıcı/kabuksa red (tek istisna
   `python -m scripts.production.indexing_submit`); heredoc/boru/-xc/-cKOD/--eval; curl
   bitişik -K<dosya>, --config=<dosya>, -d@dosya.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.hooks import kesim_guard as kg
from scripts.hooks import outward_action_gate as gate
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, HARIC_SLUG, MARKA_CRM, REKLAM_GOREV, SEO_GOREV, kesim_verisi,
    kesim_yaz, kesim_yok,
)

U = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
UUID = "0f0e0d0c-0b0a-4999-8888-777766665555"
_API = "https://indexing.googleapis.com/v3/urlNotifications:publish"
_HARIC_GOVDE = f"{{\"url\":\"https://{HARIC_ALAN}/a\"}}"
_REPO = Path(__file__).resolve().parents[2]


def _mod(tmp_path, monkeypatch, mod: str = "liste"):
    ek = {"seo_gorev_kimlikleri": [SEO_GOREV]} if mod == "liste" else {}
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma=mod, **ek))


def _c(op: str, **girdi) -> bool:
    return kg.crm_yazma_engelli(U + op, girdi)[0]


def _ev(cmd: str, cwd: str | None = None):
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1",
         "cwd": cwd or str(_REPO)}
    return gate.evaluate(p, has_consent_fn=lambda *_a, **_k: True,
                         session_id_fn=lambda _p: "s-1",
                         workspace_fn=lambda: Path("/nonexistent-ws"),
                         slug_fn=lambda *_a, **_k: "p", log_fn=lambda *_a, **_k: None)


# ----------------------------------------------------------------- #1 müşteri
@pytest.mark.parametrize("op", ["update_customer", "set_customer_active", "add_customer_note"])
@pytest.mark.parametrize("girdi", [
    {"customer": HARIC_CRM, "id": UUID},
    {"customer": HARIC_CRM, "customer_name": "all"},
    {"customer": HARIC_CRM, "customer_name": MARKA_CRM},
    {"customer": HARIC_CRM, "id": "Başka Ltd"},
    {"name": "Yeni Ad"},
])
def test_t1_musteri_alanlari_her_biri_sinanir(tmp_path, monkeypatch, op, girdi):
    _mod(tmp_path, monkeypatch, "izin")
    assert _c(op, **girdi) is True


def test_t1_tutarli_alanlar_gecer(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "izin")
    assert _c("update_customer", customer=HARIC_CRM, customer_name="ÖRNEK HARİÇ LTD",
              name="Örnek Hariç Limited") is False
    assert _c("create_customer", name="Yepyeni Ltd") is False
    assert _c("create_customer", name=MARKA_CRM) is True


# ----------------------------------------------------------------- #2 toplu
def test_t2_toplu_kimlikli_oge_gorev_kuralina_tabi(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "red")
    girdi = {"items": [{"id": REKLAM_GOREV, "customer": HARIC_CRM}]}
    assert kg.crm_yazma_engelli(U + "bulk_update_tasks", girdi)[0] is True


def test_t2_toplu_kimlikli_oge_musteri_karari_da(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "izin")
    assert kg.crm_yazma_engelli(U + "bulk_update_tasks",
                                {"items": [{"id": REKLAM_GOREV, "customer": MARKA_CRM}]})[0] is True
    assert kg.crm_yazma_engelli(U + "bulk_update_tasks",
                                {"items": [{"id": REKLAM_GOREV, "customer": HARIC_CRM}]}) == (False, "")
    # görev kuralı (izin) geçse de müşteri kararı 'all'ı reddeder
    assert kg.crm_yazma_engelli(U + "bulk_update_tasks",
                                {"items": [{"id": REKLAM_GOREV, "customer": "all"}]})[0] is True


def test_t2_toplu_kimliksiz_oge_olusturma_kurali(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch, "red")
    assert kg.crm_yazma_engelli(U + "bulk_add_tasks",
                                {"tasks": [{"customer": HARIC_CRM, "title": "a"}]}) == (False, "")


# ----------------------------------------------------------------- #3 kapı
@pytest.mark.parametrize("cmd", [
    f"python3 <<'PY'\nimport urllib.request\nE='{_API}'\nU='https://{HARIC_ALAN}/a'\nPY",
    f"bash <<EOF\ncurl -X POST {_API} -d '{_HARIC_GOVDE}'\nEOF",
    f"echo \"curl -X POST {_API} -d '{_HARIC_GOVDE}'\" | bash",
    f"printf 'import urllib.request\\nE=\"{_API}\"\\n' | python3 - # https://{HARIC_ALAN}/a",
    f"bash -xc \"curl -X POST {_API} -d '{_HARIC_GOVDE}'\"",
    f"python3 -c\"import urllib.request;urllib.request.urlopen('{_API}')\" # https://{HARIC_ALAN}/a",
    f"node --eval \"fetch('{_API}',{{method:'POST',body:'https://{HARIC_ALAN}/a'}})\"",
    f"pwsh --command \"Invoke-WebRequest {_API} -Method Post\" # https://{HARIC_ALAN}/a",
    f"sudo -u x nice timeout 5 python3 -c \"print('{_API}')\" # https://{HARIC_ALAN}/a",
])
def test_t3_yorumlayici_ya_da_kabukla_index_red(tmp_path, monkeypatch, cmd):
    _mod(tmp_path, monkeypatch)
    assert _ev(cmd)[0] == 2


@pytest.mark.parametrize("cmd", [
    f"curl -q -X POST {_API} -H 'R: https://{HARIC_ALAN}/a' -K{{cfg}}",
    f"curl -X POST {_API} -H 'R: https://{HARIC_ALAN}/a' --config={{cfg}}",
    f"curl -X POST {_API} -H 'R: https://{HARIC_ALAN}/a' -d@{{cfg}}",
])
def test_t3_curl_bitisik_dolayli_secenekler_red(tmp_path, monkeypatch, cmd):
    _mod(tmp_path, monkeypatch)
    cfg = tmp_path / "c.cfg"
    cfg.write_text('data = "x"\n', encoding="utf-8")
    assert _ev(cmd.format(cfg=cfg))[0] == 2


@pytest.mark.parametrize("cmd", [
    'python3 -c "print(1)"', 'bash -c "ls"', "sh -c 'echo URL_UPDATED'",
    "echo URL_UPDATED", "grep -rn urlList scripts/", "python3 -m pytest -q tests/hooks",
    "grep -rn 'indexing.googleapis.com' scripts/ | head",
    f"curl -X POST {_API} -d '{_HARIC_GOVDE}'",
    f"python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} https://{HARIC_ALAN}/a",
])
def test_t3_yanlis_red_yok(tmp_path, monkeypatch, cmd):
    _mod(tmp_path, monkeypatch)
    assert _ev(cmd) == (0, [])


def test_t3_kesim_yokken_degisiklik_yok(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    assert _ev(f"python3 <<'PY'\nE='{_API}'\nPY") == (0, [])


# ----------------------------------------------------------------- probe5 CRM sapmaları
def test_p5_start_timer_gorevsiz_ads_panosu_gecer(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch)
    assert _c("start_timer", customer=MARKA_CRM, board="ads") is False
    assert _c("start_timer", customer=MARKA_CRM) is True
    assert _c("start_timer", task=SEO_GOREV, board="ads") is True


def test_p5_uuid_sunucuda_salt_okuma_seo_kimligiyle_gecer(tmp_path, monkeypatch):
    _mod(tmp_path, monkeypatch)
    gmail = "mcp__17558463-b28c-4070-8a94-6e5be30511b2__"
    assert kg.crm_yazma_engelli(gmail + "get_thread", {"id": SEO_GOREV}) == (False, "")
    assert kg.crm_yazma_engelli(gmail + "forward", {"id": SEO_GOREV})[0] is True


# ------------------------------------------------------- ek bulgu: -m istisnası taklidi
@pytest.mark.parametrize("cmd", [
    f"bash -c \"curl -X POST {_API} -d '{_HARIC_GOVDE}'\" -m scripts.production.indexing_submit",
    f"python3 -c \"import urllib.request;urllib.request.urlopen('{_API}')\" -m "
    f"scripts.production.indexing_submit # https://{HARIC_ALAN}/a",
    f"node -e \"fetch('{_API}')\" -m scripts.production.indexing_submit # https://{HARIC_ALAN}/a",
    f"python3 -m scripts.production.indexing_submit <<'PY' # https://{HARIC_ALAN}/a\nE='{_API}'\nPY",
    # ayırıcısız kod (bölünmez) + sonda -m: istisna yalnız tokens[1:3] kanonikse
    f"python3 -c \"__import__('urllib.request').request.urlopen('{_API}')\" -m "
    f"scripts.production.indexing_submit https://{HARIC_ALAN}/a",
    # kanonik konumda ama Python dışı çalıştırıcı
    f"bash -m scripts.production.indexing_submit gonder.sh {_API} https://{HARIC_ALAN}/a",
    # kanonik biçim + kod bayrağı
    f"python3 -m scripts.production.indexing_submit -c \"urlopen('{_API}')\" https://{HARIC_ALAN}/a",
    f"echo \"E='{_API}'\" | python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} "
    f"https://{HARIC_ALAN}/a",
])
def test_ek_m_istisnasi_taklit_edilemez(tmp_path, monkeypatch, cmd):
    _mod(tmp_path, monkeypatch)
    assert _ev(cmd)[0] == 2


def test_ek_m_pythonpath_onekli_artik_red(tmp_path, monkeypatch):
    """K-8e-10 izin listesi: PYTHONPATH ataması gölge modül yolu açar → kanonik değil, red."""
    _mod(tmp_path, monkeypatch)
    assert _ev(f"PYTHONPATH=x python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} "
               f"https://{HARIC_ALAN}/a")[0] == 2


@pytest.mark.parametrize("cmd", [
    f"python3 -m scripts.production.indexing_submit submit {HARIC_SLUG} https://{HARIC_ALAN}/a",
])
def test_ek_m_istisnasi_kanonik_bicim_gecer(tmp_path, monkeypatch, cmd):
    _mod(tmp_path, monkeypatch)
    assert _ev(cmd) == (0, [])
