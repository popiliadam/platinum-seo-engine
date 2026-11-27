"""Faz 8e — scripts/hooks/kesim_gate.py: AdsCRM görev yazmalarını kesimde reddeden
PreToolUse kancası (çıkış 2 = red, stderr Türkçe) ve hooks/pre-tool-use.json kaydı."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.hooks import kesim_gate
from tests._kesim_fixture import (
    HARIC_CRM, MARKA_CRM, kesim_verisi, kesim_yaz, kesim_yok,
)

_REPO = Path(__file__).resolve().parents[2]
_HOOK = _REPO / "scripts" / "hooks" / "kesim_gate.py"
CRM = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"


def _calistir(payload, kesim_yol: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "PSEO_KESIM_JSON": str(kesim_yol)}
    veri = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, str(_HOOK)], input=veri, capture_output=True,
                          text=True, env=env, timeout=30)


def _p(op: str, girdi: dict) -> dict:
    return {"tool_name": CRM + op, "tool_input": girdi, "hook_event_name": "PreToolUse"}


def test_kesim_negatif_adscrm(tmp_path, monkeypatch):
    """NEGATİF 3/4 — AdsCRM: marka müşterisine SEO panosunda görev açmak reddedilir."""
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _calistir(_p("create_task", {"customer": MARKA_CRM, "title": "t",
                                     "due_date": "2026-12-02", "board": "seo"}), yol)
    assert r.returncode == 2
    assert "kesim" in r.stderr and MARKA_CRM in r.stderr


def test_haric_musteri_izinli(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _calistir(_p("create_task", {"customer": HARIC_CRM, "title": "t",
                                     "due_date": "2026-12-02", "board": "seo"}), yol)
    assert r.returncode == 0, r.stderr


def test_board_ads_izinli(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _calistir(_p("create_from_template", {"customer": MARKA_CRM, "template": "x",
                                              "due_date": "2026-12-02", "board": "ads"}), yol)
    assert r.returncode == 0, r.stderr


def test_gorev_kimlikli_red_ve_izin(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _calistir(_p("set_task_status", {"id": "x", "status": "done"}), yol)
    assert r.returncode == 2 and "gorev_kimlikli_yazma=izin" in r.stderr
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(gorev_kimlikli_yazma="izin"))
    assert _calistir(_p("set_task_status", {"id": "x", "status": "done"}), yol).returncode == 0


def test_kesim_yokken_izinli(tmp_path, monkeypatch):
    yol = kesim_yok(tmp_path, monkeypatch)
    r = _calistir(_p("create_task", {"customer": MARKA_CRM, "board": "seo"}), yol)
    assert r.returncode == 0, r.stderr


def test_bozuk_kesim_kapali_basarisizlik(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch, "[")
    r = _calistir(_p("create_task", {"customer": HARIC_CRM, "board": "ads"}), yol)
    assert r.returncode == 2 and "kesim.json okunamadı" in r.stderr


def test_bozuk_stdin_kesim_varken_red_yokken_gecer(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    assert _calistir("{bozuk", yol).returncode == 2
    yok = kesim_yok(tmp_path, monkeypatch)
    assert _calistir("{bozuk", yok).returncode == 0


def test_beklenmeyen_hata_kesim_varken_red(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)

    def patla(*_a, **_k):
        raise RuntimeError("beklenmeyen")

    monkeypatch.setattr(kesim_gate.kesim_guard, "crm_yazma_engelli", patla)
    assert kesim_gate.karar(_p("create_task", {"customer": HARIC_CRM}))[0] == 2
    kesim_yok(tmp_path, monkeypatch)
    assert kesim_gate.karar(_p("create_task", {"customer": HARIC_CRM}))[0] == 0


def test_eklenti_mcp_sunuculari_crm_adayi(tmp_path, monkeypatch):
    """.mcp.json'daki sunucular (eklentinin kendi CRM'i dahil) ek ad olarak okunur."""
    adlar = kesim_gate.eklenti_sunuculari()
    assert adlar and "gsc" in adlar


def test_crm_olmayan_mcp_araci_dokunulmaz(tmp_path, monkeypatch):
    yol = kesim_yaz(tmp_path, monkeypatch)
    r = _calistir({"tool_name": "mcp__gsc__search_analytics", "tool_input": {}}, yol)
    assert r.returncode == 0


def test_pre_tool_use_json_kaydi():
    spec = json.loads((_REPO / "hooks" / "pre-tool-use.json").read_text(encoding="utf-8"))
    bloklar = [b for b in spec["hooks"]["PreToolUse"]
               if any("kesim_gate.py" in h["command"] for h in b["hooks"])]
    assert len(bloklar) == 1
    assert bloklar[0]["matcher"] == "mcp__.*"
    assert "${CLAUDE_PLUGIN_ROOT}/scripts/hooks/kesim_gate.py" in bloklar[0]["hooks"][0]["command"]
