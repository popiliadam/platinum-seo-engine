"""Faz 8e — kesim (cutover) testlerinin ortak sahte kesim.json'u.

Marka adları SAHTE: CI 5. adım gerçek müşteri slug'larını repoda yasaklar.
Yardımcılar HOME'u tmp'ye çevirir ve PSEO_WORKSPACE_ROOT'u kaldırır: kesim_guard
varsayılan yollara (workspace + ~/.config/pseo) da baktığı için testler makinedeki
gerçek kesim.json'u asla görmez (alt süreçler dahil).
"""
from __future__ import annotations

import json
from pathlib import Path

MARKA_SLUG = "marka-a-tr"
MARKA_CRM = "Marka A Iğdır"
MARKA_ALAN = "marka-a.com.tr"
HARIC_SLUG = "ornek-haric"
HARIC_CRM = "Örnek Hariç Ltd"
HARIC_ALAN = "ornek-haric.com"
SEO_GOREV = "aaaaaaaa-1111-4222-8333-444444444444"
REKLAM_GOREV = "bbbbbbbb-1111-4222-8333-444444444444"


def kesim_verisi(**degisiklik) -> dict:
    """Geçerli bir kesim.json gövdesi (yeni dict; çağıranın verisi değişmez)."""
    temel = {
        "surum": 1,
        "kesim_tarihi": "2026-12-01",
        "markalar": [
            {"slug": MARKA_SLUG, "crm_adlari": [MARKA_CRM], "alan_adlari": [MARKA_ALAN]},
        ],
        "haric": [HARIC_SLUG],
        "haric_alan_adlari": [HARIC_ALAN],
        "gorev_kimlikli_yazma": "red",
    }
    return {**temel, **degisiklik}


def _yalit(tmp_path: Path, monkeypatch) -> None:
    ev = tmp_path / "ev"
    ev.mkdir(exist_ok=True)
    monkeypatch.setenv("HOME", str(ev))
    monkeypatch.delenv("PSEO_WORKSPACE_ROOT", raising=False)


def kesim_yaz(tmp_path: Path, monkeypatch, veri: dict | str | None = None) -> Path:
    """kesim.json'u tmp_path'e yazar ve PSEO_KESIM_JSON'u ona yöneltir."""
    _yalit(tmp_path, monkeypatch)
    yol = tmp_path / "kesim.json"
    govde = kesim_verisi() if veri is None else veri
    yol.write_text(govde if isinstance(govde, str) else json.dumps(govde, ensure_ascii=False),
                   encoding="utf-8")
    monkeypatch.setenv("PSEO_KESIM_JSON", str(yol))
    return yol


def kesim_yok(tmp_path: Path, monkeypatch) -> Path:
    """PSEO_KESIM_JSON var olmayan bir dosyayı gösterir ve varsayılan yollar da boş → kesim yok."""
    _yalit(tmp_path, monkeypatch)
    yol = tmp_path / "yok" / "kesim.json"
    monkeypatch.setenv("PSEO_KESIM_JSON", str(yol))
    return yol
