#!/usr/bin/env python3
"""kesim_guard.py — SEO geçişi kesim (cutover) koruması. Salt standart kütüphane.

Kesimden sonra SEO markalarının işi sunucuya geçer; Mac tarafındaki yazımlar
(master.xlsx, AdsCRM SEO görevleri, Indexing) o markalar için reddedilir.

kesim.json yolu (aday sırası; VAR olan ilk aday kullanılır):
  1. ``$PSEO_KESIM_JSON`` (testler ve elle prova; yoksa sonraki adaylara bakılır)
  2. ``$PSEO_WORKSPACE_ROOT/shared/kesim.json``
  3. ``~/.config/pseo/config.json`` → ``workspace_root``/shared/kesim.json
Hiçbiri yoksa kesim yok → her şey izinli.

Şema (marka listesi KODA YAZILMAZ; dosyanın kendisinde durur). Bilinmeyen üst düzey
alanlar serbesttir (sunucu onay sözü, adım işaretleri taşır)::

  {"surum": 1, "kesim_tarihi": "YYYY-AA-GG",
   "markalar": [{"slug": "...", "crm_adlari": ["..."], "alan_adlari": ["ornek.com"]}],
   "haric": ["slug", ...],
   "haric_alan_adlari": ["haric.com", ...],            # isteğe bağlı; index izni yalnız bunlara
   "gorev_kimlikli_yazma": "red" | "izin" | "liste",   # ZORUNLU
   "seo_gorev_kimlikleri": ["<uuid>", ...]}            # "liste" modunda zorunlu, boş olamaz

Dosya var ama okunamıyor / bozuk / şema dışı → KAPALI BAŞARISIZLIK: korunan her
işlem (hariç dahil) reddedilir, neden "kesim.json okunamadı".

Karar fonksiyonları ``(engelli: bool, neden: str)`` döndürür. CLI:
  python3 scripts/hooks/kesim_guard.py kontrol --slug <slug> --komut <ad>
engelliyse stderr'e Türkçe neden + çıkış 2, değilse 0.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping
from urllib.parse import unquote, urlparse

ENV_KESIM = "PSEO_KESIM_JSON"
ENV_WORKSPACE = "PSEO_WORKSPACE_ROOT"
OKUNAMADI = "kesim.json okunamadı"
IZINLI: tuple[bool, str] = (False, "")

_TARIH_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_UUID_RE = re.compile(rf"^{_UUID}$", re.I)
_CRM_SUNUCU_RE = re.compile(rf"(?:claude_ai_)?ads_?crm|{_UUID}", re.I)
_ARAC_RE = re.compile(r"^mcp__(.+?)__([a-z_]+)$")
_URL_RE = re.compile(r"(?=(https?://[^\s'\"`)\\<>&|;]+))", re.I)
OLUSTURMA_OPS = frozenset({"create_task", "create_from_template", "add_task",
                           "create_recurring_template"})
GOREV_KIMLIKLI_OPS = frozenset({
    "update_task", "set_task_status", "add_comment", "add_check_note", "toggle_subtask",
    "edit_subtasks", "claim_task", "log_time", "start_timer", "stop_timer",
    "move_task", "complete_task", "update_recurring_template",
})
MODLAR = ("red", "izin", "liste")


class KesimOkunamadi(Exception):
    """kesim.json var ama güvenle okunamıyor (kapalı başarısızlık)."""


@dataclass(frozen=True)
class Marka:
    slug: str
    crm_adlari: tuple[str, ...]
    alan_adlari: tuple[str, ...]


@dataclass(frozen=True)
class Kesim:
    kesim_tarihi: str
    markalar: tuple[Marka, ...]
    haric: frozenset[str]
    haric_alanlari: tuple[str, ...]
    gorev_kimlikli_yazma: str
    seo_gorevleri: frozenset[str]


# --------------------------------------------------------------------------- yol
def _config_workspace() -> Path | None:
    cfg = Path(os.path.expanduser(os.path.join("~", ".config", "pseo", "config.json")))
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8")).get("workspace_root")
    except (OSError, ValueError, AttributeError):
        return None
    return Path(os.path.expanduser(raw)) if isinstance(raw, str) and raw else None


def _aday_yollar(environ: Mapping[str, str]) -> list[Path]:
    adaylar = [Path(os.path.expanduser(environ[ENV_KESIM]))] if environ.get(ENV_KESIM) else []
    if environ.get(ENV_WORKSPACE):
        adaylar.append(Path(os.path.expanduser(environ[ENV_WORKSPACE])) / "shared" / "kesim.json")
    cfg = _config_workspace()
    if cfg is not None:
        adaylar.append(cfg / "shared" / "kesim.json")
    return adaylar


def kesim_yolu(environ: Mapping[str, str] = os.environ) -> Path | None:
    """Var olan ilk kesim.json adayı; hiçbiri yoksa None (kesim yok)."""
    for yol in _aday_yollar(environ):
        if yol.exists():
            return yol
    return None


def kesim_aktif(environ: Mapping[str, str] = os.environ) -> bool:
    """kesim.json VAR mı (içeriğine bakmadan) — kapalı başarısızlık kararı için."""
    try:
        return kesim_yolu(environ) is not None
    except Exception:  # yol bile çözülemiyorsa güvenli taraf: aktif say
        return True


# ------------------------------------------------------------------------- şema
def _str_listesi(deger, alan: str, bos_olabilir: bool = False) -> tuple[str, ...]:
    if not isinstance(deger, list) or not all(isinstance(x, str) and x.strip() for x in deger):
        raise KesimOkunamadi(f"{alan} metin listesi olmalı")
    if not deger and not bos_olabilir:
        raise KesimOkunamadi(f"{alan} boş olamaz")
    return tuple(x.strip() for x in deger)


def _marka(veri) -> Marka:
    if not isinstance(veri, dict) or set(veri) != {"slug", "crm_adlari", "alan_adlari"}:
        raise KesimOkunamadi("marka alanları slug/crm_adlari/alan_adlari olmalı")
    slug = veri["slug"]
    if not isinstance(slug, str) or not slug.strip():
        raise KesimOkunamadi("marka slug'ı boş")
    return Marka(slug.strip().casefold(), _str_listesi(veri["crm_adlari"], "crm_adlari"),
                 tuple(alan_norm(a) for a in _str_listesi(veri["alan_adlari"], "alan_adlari")))


def _gorev_kimlikleri(veri: dict, mod: str) -> frozenset[str]:
    if "seo_gorev_kimlikleri" not in veri:
        if mod == "liste":
            raise KesimOkunamadi("liste modunda seo_gorev_kimlikleri zorunlu")
        return frozenset()
    kimlikler = _str_listesi(veri["seo_gorev_kimlikleri"], "seo_gorev_kimlikleri",
                             bos_olabilir=mod != "liste")
    if not all(_UUID_RE.match(k) for k in kimlikler):
        raise KesimOkunamadi("seo_gorev_kimlikleri UUID olmalı")
    return frozenset(k.lower() for k in kimlikler)


def _dogrula(veri) -> Kesim:
    zorunlu = {"surum", "kesim_tarihi", "markalar", "haric", "gorev_kimlikli_yazma"}
    if not isinstance(veri, dict) or not zorunlu <= set(veri):
        raise KesimOkunamadi("zorunlu alanlar eksik ya da gövde nesne değil")
    if veri["surum"] != 1 or not _TARIH_RE.match(str(veri["kesim_tarihi"])):
        raise KesimOkunamadi("surum 1 ve kesim_tarihi YYYY-AA-GG olmalı")
    if not isinstance(veri["markalar"], list):
        raise KesimOkunamadi("markalar liste olmalı")
    markalar = tuple(_marka(m) for m in veri["markalar"])
    haric = frozenset(s.casefold() for s in _str_listesi(veri["haric"], "haric", bos_olabilir=True))
    if haric & {m.slug for m in markalar}:
        raise KesimOkunamadi("bir slug hem markalar hem haric listesinde")
    haric_alanlari = tuple(alan_norm(a) for a in _str_listesi(
        veri.get("haric_alan_adlari", []), "haric_alan_adlari", bos_olabilir=True))
    mod = veri["gorev_kimlikli_yazma"]
    if mod not in MODLAR:
        raise KesimOkunamadi("gorev_kimlikli_yazma red|izin|liste olmalı")
    return Kesim(veri["kesim_tarihi"], markalar, haric, haric_alanlari, mod,
                 _gorev_kimlikleri(veri, mod))


def kesim_yukle(environ: Mapping[str, str] = os.environ) -> Kesim | None:
    """Kesim yoksa None; dosya bozuk/şema dışıysa KesimOkunamadi."""
    yol = kesim_yolu(environ)
    if yol is None:
        return None
    try:
        veri = json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise KesimOkunamadi(f"{yol}: {exc}") from exc
    return _dogrula(veri)


def _durum() -> tuple[Kesim | None, tuple[bool, str] | None]:
    """(kesim, hata kararı). Hata kararı doluysa korunan işlem reddedilir."""
    try:
        return kesim_yukle(), None
    except Exception as exc:  # her türlü okuma hatası → kapalı başarısızlık
        return None, (True, f"{OKUNAMADI} ({exc}) — güvenli tarafta reddedildi")


# ------------------------------------------------------------------ normalleştir
def ad_norm(metin: str) -> str:
    """Türkçe ve büyük/küçük harf duyarsız ad karşılaştırma anahtarı."""
    ayrik = unicodedata.normalize("NFKD", metin.replace("ı", "i").replace("İ", "I"))
    duz = "".join(c for c in ayrik if not unicodedata.combining(c)).casefold()
    return " ".join(duz.split())


def alan_norm(alan: str) -> str:
    """``www.``, port, son nokta ve büyük/küçük harf bağımsız alan adı."""
    host = alan.strip().lower().rstrip(".")
    host = host.split(":", 1)[0]
    return host[4:] if host.startswith("www.") else host


def url_host(url: str) -> str:
    metin = url.strip()
    parca = urlparse(metin if "://" in metin else "//" + metin)
    return alan_norm(parca.hostname or "")


def _alan_eslesir(host: str, alan: str) -> bool:
    return bool(host) and (host == alan or host.endswith("." + alan))


def urller(metin: str) -> list[str]:
    """Metindeki (yüzde-kodlu ve iç içe olanlar dahil) bütün http(s) URL'leri."""
    return [m.group(1) for m in _URL_RE.finditer(unquote(metin))]


def hizmet_ucu_mu(url: str) -> bool:
    """Index servislerinin kendi alanları (sayfa URL'si sayılmaz)."""
    host = url_host(url)
    return any(_alan_eslesir(host, h) for h in
               ("googleapis.com", "indexnow.org", "bing.com", "yandex.com", "yandex.ru",
                "google.com"))


def index_ucu_mu(url: str) -> bool:
    """Indexing API, IndexNow (api.indexnow.org, Bing, Yandex) ya da google.com/ping."""
    host, yol = url_host(url), urlparse(url).path.lower()
    if host == "indexing.googleapis.com" or _alan_eslesir(host, "indexnow.org"):
        return True
    if any(_alan_eslesir(host, h) for h in ("bing.com", "yandex.com", "yandex.ru")):
        return "/indexnow" in yol
    return _alan_eslesir(host, "google.com") and yol.startswith("/ping")


# --------------------------------------------------------------------- kararlar
def _red_metni(kesim: Kesim, marka: Marka, ne: str) -> str:
    return (f"kesim {kesim.kesim_tarihi}: '{marka.slug}' SEO markası sunucuya taşındı; "
            f"Mac tarafı {ne} yapamaz (kesim.json). Bu iş artık sunucu Asistanı'nda.")


def slug_engelli(slug: str) -> tuple[bool, str]:
    kesim, hata = _durum()
    if hata is not None:
        return hata
    anahtar = slug.strip().casefold() if isinstance(slug, str) else ""
    if kesim is None or anahtar in kesim.haric:
        return IZINLI
    for marka in kesim.markalar:
        if marka.slug == anahtar:
            return True, _red_metni(kesim, marka, "bu yazımı")
    return IZINLI


def _url_karari(kesim: Kesim, url: str) -> tuple[bool, str]:
    host = url_host(url)
    for marka in kesim.markalar:
        if any(_alan_eslesir(host, alan) for alan in marka.alan_adlari):
            return True, _red_metni(kesim, marka, f"index işlemi ({url})")
    if any(_alan_eslesir(host, alan) for alan in kesim.haric_alanlari):
        return IZINLI
    return True, (f"kesim {kesim.kesim_tarihi}: index işlemi ({url}) hariç alan adlarından "
                  "birine ait değil — kesim aktifken yalnız kesim.json haric_alan_adlari "
                  "için index yapılır; reddedildi")


def index_engelli(urls: Iterable[str]) -> tuple[bool, str]:
    """Kesim aktifken izin YALNIZ: URL listesi boş değil ve hepsi hariç alan adında."""
    kesim, hata = _durum()
    if hata is not None:
        return hata
    if kesim is None:
        return IZINLI
    liste = [u for u in urls if isinstance(u, str) and u.strip()]
    if not liste:
        return True, ("kesim aktif ve index işleminin sayfa URL'leri çıkarılamadı — "
                      "güvenli tarafta reddedildi (URL'leri komutta açıkça ver)")
    kararlar = [_url_karari(kesim, u) for u in liste]
    marka_red = [k for k, u in zip(kararlar, liste) if k[0] and "SEO markası" in k[1]]
    redler = marka_red or [k for k in kararlar if k[0]]
    return redler[0] if redler else IZINLI


def _crm_sunucusu_mu(sunucu: str, ek_sunucular: Iterable[str]) -> bool:
    if _CRM_SUNUCU_RE.fullmatch(sunucu):
        return True
    return any(sunucu == s or re.fullmatch(rf"plugin_.+?_{re.escape(s)}", sunucu)
               for s in ek_sunucular)


def _marka_musterisi(kesim: Kesim, musteri) -> Marka | None:
    if not isinstance(musteri, str):
        return None
    anahtar = ad_norm(musteri)
    for marka in kesim.markalar:
        if any(ad_norm(ad) == anahtar for ad in marka.crm_adlari):
            return marka
    return None


def _ads_panosu(girdi: Mapping) -> bool:
    board = girdi.get("board")
    return isinstance(board, str) and ad_norm(board) == "ads"


def _olusturma_karari(kesim: Kesim, girdi: Mapping, crm: bool) -> tuple[bool, str]:
    musteri = girdi.get("customer") or girdi.get("customer_name")
    if not isinstance(musteri, str) or not musteri.strip():
        if not crm:
            return IZINLI  # müşterisiz, CRM dışı bir aracın görevi
        return True, ("kesim aktif ve görevin müşterisi belirlenemedi — müşteriyi tam "
                      "adıyla ver ya da reklam işi ise board='ads'")
    if _ads_panosu(girdi):
        return IZINLI
    if not crm:  # CRM dışı araç: 'all'/kimlik kuralları yok, yalnız marka adı
        marka = _marka_musterisi(kesim, musteri)
        return IZINLI if marka is None else (
            True, _red_metni(kesim, marka, f"'{musteri}' için SEO görevi yazımı"))
    if ad_norm(musteri) == "all":
        return True, (f"kesim {kesim.kesim_tarihi}: customer='all' SEO markalarını da kapsar; "
                      "kesim aktifken yalnız board='ads' ile açılabilir — reddedildi")
    if _UUID_RE.match(musteri.strip()):
        return True, ("kesim aktif ve müşteri kimlikle verildi, SEO markası olup olmadığı "
                      "doğrulanamıyor — müşteriyi tam adıyla ver ya da board='ads'")
    marka = _marka_musterisi(kesim, musteri)
    if marka is None:
        return IZINLI
    return True, _red_metni(kesim, marka, f"'{musteri}' için SEO görevi yazımı")


_KIMLIK_ALANLARI = ("id", "task_id", "task")


def _liste_karari(kesim: Kesim, girdi: Mapping, op: str) -> tuple[bool, str]:
    """liste modu: kimlik alanlarından HERHANGİ biri SEO listesinde → red."""
    if op == "update_recurring_template":
        return True, ("kesim aktif (liste modu): şablon kimlikleri görev listesinde yer almaz, "
                      "update_recurring_template her zaman reddedilir")
    kimlikler = [girdi[k].strip().lower() for k in _KIMLIK_ALANLARI
                 if isinstance(girdi.get(k), str) and girdi[k].strip()]
    seo = [k for k in kimlikler if k in kesim.seo_gorevleri]
    if seo:
        return True, (f"kesim {kesim.kesim_tarihi}: görev {seo[0]} kesim dökümündeki SEO "
                      "görevlerinden (seo_gorev_kimlikleri); Mac tarafı yazamaz — iş sunucu "
                      "Asistanı'nda")
    if kimlikler or op == "stop_timer":
        return IZINLI
    musteri = girdi.get("customer")
    if isinstance(musteri, str) and musteri.strip() and not _UUID_RE.match(musteri.strip()) \
            and ad_norm(musteri) != "all":
        return IZINLI  # marka müşterisi ise üstte zaten reddedildi
    return True, "kesim aktif (liste modu) ve görev kimliği/müşteri girdide yok — reddedildi"


def _gorev_kimlikli_karari(kesim: Kesim, girdi: Mapping, op: str) -> tuple[bool, str]:
    hedef = _marka_musterisi(kesim, girdi.get("customer"))
    if hedef is not None:
        return True, _red_metni(kesim, hedef, "görevi bu müşteriye taşıma")
    if kesim.gorev_kimlikli_yazma == "izin":
        return IZINLI
    if kesim.gorev_kimlikli_yazma == "liste":
        return _liste_karari(kesim, girdi, op)
    return True, (f"kesim {kesim.kesim_tarihi}: görev kimlikli AdsCRM yazımında müşteri "
                  "bilgisi yok, SEO markası olup olmadığı doğrulanamıyor — reddedildi. "
                  "Reklam görevi ise kesim.json gorev_kimlikli_yazma=izin (ya da liste) "
                  "yapılabilir veya iş sunucu Asistanı'ndan yürütülür.")


def crm_yazma_engelli(tool_name: str, tool_input, *,
                      ek_sunucular: Iterable[str] = ()) -> tuple[bool, str]:
    """Oluşturma işlemleri sunucu adından bağımsız (karar müşteriye bağlı); görev
    kimlikli işlemler yalnız CRM sunucularında (AdsCRM adları/UUID + ek_sunucular)."""
    eslesme = _ARAC_RE.match(tool_name) if isinstance(tool_name, str) else None
    if eslesme is None:
        return IZINLI
    sunucu, op = eslesme.groups()
    crm = _crm_sunucusu_mu(sunucu, tuple(ek_sunucular))
    if op not in OLUSTURMA_OPS and not (crm and op in GOREV_KIMLIKLI_OPS):
        return IZINLI
    kesim, hata = _durum()
    if hata is not None:
        return hata
    if kesim is None:
        return IZINLI
    girdi = tool_input if isinstance(tool_input, Mapping) else {}
    if op in OLUSTURMA_OPS:
        return _olusturma_karari(kesim, girdi, crm)
    return _gorev_kimlikli_karari(kesim, girdi, op)


# -------------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kesim_guard.py")
    alt = p.add_subparsers(dest="cmd", required=True)
    k = alt.add_parser("kontrol", help="slug kesim nedeniyle engelli mi")
    k.add_argument("--slug", required=True)
    k.add_argument("--komut", required=True)
    args = p.parse_args(argv)
    engelli, neden = slug_engelli(args.slug)
    if engelli:
        sys.stderr.write(f"KESİM: /{args.komut} durduruldu — {neden}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
