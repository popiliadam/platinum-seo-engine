"""Faz 8e — outward_action_gate.py index işlemlerine kesim kontrolü + indexing_submit.

Kesim RED'i onay defterinden ÖNCE gelir (onay kesimi aşamaz). Kesim yokken gate'in
mevcut davranışı (kademe + onay defteri) değişmez.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.hooks import outward_action_gate as gate
from scripts.production import indexing_submit
from tests._kesim_fixture import HARIC_ALAN, MARKA_ALAN, MARKA_SLUG, HARIC_SLUG, kesim_yaz, kesim_yok

_REPO = Path(__file__).resolve().parents[2]
_GATE = _REPO / "scripts" / "hooks" / "outward_action_gate.py"
_API = "https://indexing.googleapis.com/v3/urlNotifications:publish"


def _curl(sayfa: str) -> str:
    govde = json.dumps({"url": sayfa, "type": "URL_UPDATED"})
    return f"curl -X POST {_API} -H 'Content-Type: application/json' -d '{govde}'"


def _bash(cmd: str, cwd: str | None = None) -> dict:
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1"}
    return {**p, "cwd": cwd} if cwd else p


def _her_sey_onayli(*_a, **_k) -> bool:
    return True


def _degerlendir(payload: dict):
    return gate.evaluate(payload, has_consent_fn=_her_sey_onayli,
                         session_id_fn=lambda _p: "s-1",
                         workspace_fn=lambda: Path("/nonexistent-ws"),
                         slug_fn=lambda *_a, **_k: "p", log_fn=lambda *_a, **_k: None)


def test_kesim_negatif_index(tmp_path, monkeypatch):
    """NEGATİF 4/4 — Indexing API'ye marka sayfası: gate süreci çıkış 2 verir."""
    yol = kesim_yaz(tmp_path, monkeypatch)
    env = {**os.environ, "PSEO_KESIM_JSON": str(yol), "HOME": str(tmp_path)}
    r = subprocess.run([sys.executable, str(_GATE)], input=json.dumps(
        _bash(_curl(f"https://www.{MARKA_ALAN}/hizmet"))), capture_output=True, text=True,
        env=env, timeout=30)
    assert r.returncode == 2
    assert "kesim" in r.stderr and MARKA_ALAN in r.stderr


def test_kesim_red_onaydan_once_gelir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    code, msgs = _degerlendir(_bash(_curl(f"https://blog.{MARKA_ALAN}/a")))
    assert code == 2 and any("kesim" in m for m in msgs)


def test_haric_alan_index_onay_akisina_gider(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir(_bash(_curl(f"https://{HARIC_ALAN}/a"))) == (0, [])


def test_kesim_yokken_mevcut_davranis(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    assert _degerlendir(_bash(_curl(f"https://{MARKA_ALAN}/a"))) == (0, [])


def test_url_cikarilamazsa_kesim_aktifken_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    code, msgs = _degerlendir(_bash(f"curl -X POST {_API} -d @-"))
    assert code == 2 and any("URL" in m for m in msgs)


def test_index_betigi_dosya_icerigi_taranir(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "gonder.py"
    betik.write_text(f'API = "{_API}"\nURLS = ["https://{MARKA_ALAN}/x"]\n', encoding="utf-8")
    code, msgs = _degerlendir(_bash("python3 gonder.py", cwd=str(tmp_path)))
    assert code == 2 and any(MARKA_ALAN in m for m in msgs)


def test_index_betigi_sh_haric_alanla_da_red(tmp_path, monkeypatch):
    """N2 (yapısal): kesimde index ucuna giden her betik red — hariç sabitli olsa bile."""
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "gonder.sh"
    betik.write_text(f'curl -X POST {_API} -d \'{{"url":"https://{HARIC_ALAN}/"}}\'\n',
                     encoding="utf-8")
    assert _degerlendir(_bash(f"bash {betik}"))[0] == 2


def test_index_modulu_m_ile_cagrilinca_taranir(tmp_path, monkeypatch):
    """`python3 -m scripts.production.indexing_submit submit <slug> <url>` (/pseo-index)."""
    kesim_yaz(tmp_path, monkeypatch)
    cmd = (f"PYTHONPATH={_REPO} python3 -m scripts.production.indexing_submit submit "
           f"{MARKA_SLUG} https://{MARKA_ALAN}/a")
    code, _msgs = _degerlendir(_bash(cmd, cwd=str(_REPO)))
    assert code == 2


def test_index_olmayan_betik_dokunulmaz(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    betik = tmp_path / "x.py"
    betik.write_text('print("https://%s/")\n' % MARKA_ALAN, encoding="utf-8")
    assert _degerlendir(_bash("python3 x.py", cwd=str(tmp_path))) == (0, [])


def test_sitemap_gonderimi_marka_alaninda_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    p = {"tool_name": "mcp__gsc__submit_sitemap", "session_id": "s-1",
         "tool_input": {"siteUrl": f"https://{MARKA_ALAN}/",
                        "feedpath": f"https://{MARKA_ALAN}/sitemap.xml"}}
    assert _degerlendir(p)[0] == 2


def test_bozuk_kesim_index_kapali(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, "{")
    code, msgs = _degerlendir(_bash(_curl(f"https://{HARIC_ALAN}/a")))
    assert code == 2 and any("kesim.json okunamadı" in m for m in msgs)


def test_index_olmayan_komutlar_etkilenmez(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert _degerlendir(_bash(f"curl https://{MARKA_ALAN}/")) == (0, [])
    assert _degerlendir(_bash("ls -la")) == (0, [])


# ------------------------------------------------------------ indexing_submit
def test_indexing_submit_marka_slug_reddeder(tmp_path, monkeypatch, capsys):
    kesim_yaz(tmp_path, monkeypatch)
    assert indexing_submit.main(["submit", MARKA_SLUG, f"https://{MARKA_ALAN}/a"]) == 2
    assert "kesim" in capsys.readouterr().err


def test_indexing_submit_marka_url_haric_slugla_da_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    assert indexing_submit.main(["submit", HARIC_SLUG, f"https://{MARKA_ALAN}/a"]) == 2
