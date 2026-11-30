#!/usr/bin/env python3
"""kesim_gate.py — PreToolUse: kesimden sonra SEO markalarına AdsCRM görev yazımını reddeder.

hooks/pre-tool-use.json'da matcher ``mcp__.*`` ile bağlıdır; CRM yazma işlemi
olmayan her MCP çağrısı kesim.json'a bile bakmadan hemen geçer. Karar
scripts/hooks/kesim_guard.py'dedir (crm_yazma_engelli). CRM sunucu adları:
claude.ai AdsCRM bağlayıcısı (ad ya da UUID) + bu eklentinin .mcp.json sunucuları
(eklentinin kendi CRM sunucusu ``mcp__<ad>__`` / ``mcp__plugin_<eklenti>_<ad>__``).

Çıkış 2 = red (Claude Code PreToolUse sözleşmesi), stderr Türkçe. Beklenmeyen hata:
kesim.json VAR ise red (kapalı başarısızlık), yoksa geç.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

_PLUGIN_ROOT = os.environ.get("CLAUDE_PLUGIN_ROOT") or str(Path(__file__).resolve().parents[2])
if _PLUGIN_ROOT not in sys.path:
    sys.path.insert(0, _PLUGIN_ROOT)

try:
    from scripts.hooks import kesim_guard  # noqa: E402
except Exception:  # kurulum bozuk: karar main()'de varsayılan yollara göre verilir
    kesim_guard = None


def _varsayilan_kesim_var() -> bool:
    """kesim_guard içe aktarılamazken: varsayılan yollardan birinde kesim.json var mı."""
    adaylar = [os.environ.get("PSEO_KESIM_JSON")]
    if os.environ.get("PSEO_WORKSPACE_ROOT"):
        adaylar.append(os.path.join(os.environ["PSEO_WORKSPACE_ROOT"], "shared", "kesim.json"))
    try:
        cfg = os.path.expanduser(os.path.join("~", ".config", "pseo", "config.json"))
        with open(cfg, encoding="utf-8") as f:
            kok = json.load(f).get("workspace_root")
        if isinstance(kok, str) and kok:
            adaylar.append(os.path.join(os.path.expanduser(kok), "shared", "kesim.json"))
    except Exception:
        pass
    return any(a and os.path.exists(os.path.expanduser(a)) for a in adaylar)


def eklenti_sunuculari() -> tuple[str, ...]:
    """Bu eklentinin .mcp.json'undaki MCP sunucu adları (okunamazsa boş)."""
    try:
        veri = json.loads((Path(_PLUGIN_ROOT) / ".mcp.json").read_text(encoding="utf-8"))
        return tuple(sorted(veri.get("mcpServers") or {}))
    except (OSError, ValueError, AttributeError):
        return ()


def karar(payload) -> tuple[int, str]:
    """(çıkış kodu, stderr mesajı) — 0 geç, 2 red."""
    try:
        if not isinstance(payload, dict):
            raise ValueError("PreToolUse girdisi nesne değil")
        engelli, neden = kesim_guard.crm_yazma_engelli(
            payload.get("tool_name") or "", payload.get("tool_input"),
            ek_sunucular=eklenti_sunuculari(),
        )
    except Exception as exc:
        if kesim_guard.kesim_aktif():
            return 2, f"KESİM: AdsCRM yazımı doğrulanamadı ({exc!r}) — güvenli tarafta reddedildi"
        return 0, ""
    return (2, f"KESİM: AdsCRM yazımı reddedildi — {neden}") if engelli else (0, "")


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception as exc:
        payload = exc  # karar() bunu "nesne değil" hatasına çevirir
    if kesim_guard is None:
        kod = 2 if _varsayilan_kesim_var() else 0
        mesaj = ("KESİM: kesim_guard içe aktarılamadı ve kesim.json var — güvenli tarafta "
                 "reddedildi (eklenti kurulumunu onar)") if kod else ""
    else:
        kod, mesaj = karar(payload)
    if mesaj:
        try:
            sys.stderr.write(mesaj + "\n")
        except Exception:  # pragma: no cover - mesaj yazılamasa da kod korunur
            pass
    return kod


if __name__ == "__main__":
    sys.exit(main())
