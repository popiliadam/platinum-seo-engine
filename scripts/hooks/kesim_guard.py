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
_ADS_SUNUCU_RE = re.compile(r"(?:claude_ai_)?ads_?crm", re.I)
_UUID_SUNUCU_RE = re.compile(_UUID, re.I)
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
# AdsCRM'de kesim aktifken açıkça izinli SALT OKUMA işlemleri; geri kalan her işlem
# oluşturma / görev kimlikli / toplu olarak sınıflanır, değilse bilinmeyen yazma → red.
SALT_OKUMA_ONEKLERI = ("list_", "get_", "search_")
SALT_OKUMA_OPS = frozenset({
    "whoami", "my_digest", "today_and_overdue", "team_stats", "time_status",
    "my_time_summary", "customer_month_report", "health_check", "board_summary",
})
# Süleyman kararı (28 Kas): reklam ve hariç müşteri işleri kesimden etkilenmez.
# SEO-DIŞI YAZMA izin listesi — kesim varken her modda geçer.
SEO_DISI_YAZMA_OPS = frozenset({
    "set_ad_budget", "record_ad_metrics", "record_meta_policy", "set_ad_alert_assignee",
    "map_ad_account", "clock_in", "clock_out", "mark_notifications_read",
    "set_notification_prefs",
})
SOHBET_OPS = frozenset({"post_chat_message"})  # yalnız board='ads' ile; SEO/boş pano → red
# Müşteri düzeyi yazmalar: marka müşterisi ya da belirsiz → red; hariç/marka dışı açık ad → geçer.
MUSTERI_DUZEYI_OPS = frozenset({"create_customer", "update_customer", "set_customer_active",
                                "add_customer_note"})
SEO_YAZMA_OPS = frozenset({"map_gsc_site"})  # kesim varken her zaman red
# Bu oturumun MCP listesindeki AdsCRM araç adları (UUID önekli bağlayıcıyı tanımak için).
BILINEN_ADSCRM_OPS = frozenset({
    "add_check_note", "add_comment", "add_customer_note", "claim_task", "clock_in",
    "clock_out", "create_customer", "create_from_template", "create_recurring_template",
    "create_task", "customer_month_report", "edit_subtasks", "get_ad_summary", "get_customer",
    "get_seo_summary", "get_task", "get_task_history", "list_ad_accounts", "list_ad_alerts",
    "list_ad_changes", "list_attachments", "list_chat_messages", "list_customer_notes",
    "list_customers", "list_gsc_sites", "list_notifications", "list_people",
    "list_recurring_templates", "list_task_templates", "list_tasks", "log_time",
    "map_ad_account", "map_gsc_site", "mark_notifications_read", "my_digest",
    "my_time_summary", "post_chat_message", "record_ad_metrics", "record_meta_policy",
    "set_ad_alert_assignee", "set_ad_budget", "set_customer_active", "set_notification_prefs",
    "set_task_status", "start_timer", "stop_timer", "team_stats", "time_status",
    "today_and_overdue", "toggle_subtask", "update_customer", "update_recurring_template",
    "update_task", "whoami",
})
# UUID önekli / eklenti sunucusunda bilinmeyen bir işlemi AdsCRM'e ait sayan sözcükler
# (Gmail create_draft, Drive trash_file, DataForSEO google_ads_* bunlara takılmaz).
_ADSCRM_SOZCUKLERI = frozenset({"task", "tasks", "subtask", "subtasks", "customer",
                                "customers", "recurring", "meeting", "timer", "clock",
                                "comment", "comments", "attachment", "attachments"})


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


def hizmet_ucu_mu(url: str, istek_hostlari: Iterable[str] = ()) -> bool:
    """Index servislerinin kendi alanları ve — YALNIZ isteğin gittiği hostlarda — yolu TAM
    ``/indexnow`` ile biten IndexNow uçları (Naver, Seznam, Yep …): sayfa URL'si sayılmaz.
    Başka her URL sayfadır: gövdede / MCP alanında / indexing_submit argümanında yolu
    ``/indexnow`` ile biten bir URL de (Fable 5. tur)."""
    host = url_host(url)
    return any(_alan_eslesir(host, h) for h in
               ("googleapis.com", "indexnow.org", "bing.com", "yandex.com", "yandex.ru",
                "google.com")) or (host in set(istek_hostlari) and
                                   urlparse(url).path.lower().rstrip("/").endswith("/indexnow"))


def index_ucu_mu(url: str) -> bool:
    """Indexing API (``/batch/indexing`` dahil), IndexNow (api.indexnow.org ve yolu ``/indexnow``
    olan HER host), Bing Webmaster ``/Submit*`` (SubmitUrl/SubmitFeed/SubmitContent), Search
    Console site haritası gönderme/silme (``/webmasters/…/sitemaps/<harita>``; liste GET'i
    değil) ya da google.com/ping. ``urlInspection`` salt okumadır, sayılmaz."""
    host, yol = url_host(url), urlparse(url).path.lower()
    if host == "indexing.googleapis.com" or _alan_eslesir(host, "indexnow.org"):
        return True
    if "/indexnow" in yol or (_alan_eslesir(host, "bing.com") and "/submit" in yol):
        return True
    if _alan_eslesir(host, "googleapis.com") and (
            "/indexing/" in yol or ("/webmasters/" in yol and "/sitemaps/" in yol)):
        return True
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


def _adscrm_islemi_mi(op: str) -> bool:
    """UUID önekli / eklenti sunucusundaki işlem AdsCRM'e özgü mü."""
    return (op in BILINEN_ADSCRM_OPS or op in OLUSTURMA_OPS or op in GOREV_KIMLIKLI_OPS
            or op.startswith("bulk_") or bool(set(op.split("_")) & _ADSCRM_SOZCUKLERI))


def _crm_sunucusu_mu(sunucu: str, op: str, ek_sunucular: Iterable[str]) -> bool:
    """AdsCRM adlı sunucuda her işlem; UUID önekli ya da eklenti (.mcp.json) sunucusunda
    yalnız AdsCRM'e özgü işlemler CRM sayılır (Gmail/Drive/DataForSEO dokunulmaz)."""
    if _ADS_SUNUCU_RE.fullmatch(sunucu):
        return True
    aday = _UUID_SUNUCU_RE.fullmatch(sunucu) or any(
        sunucu == s or re.fullmatch(rf"plugin_.+?_{re.escape(s)}", sunucu) for s in ek_sunucular)
    return bool(aday) and _adscrm_islemi_mi(op)


def _salt_okuma_mi(op: str) -> bool:
    return op.startswith(SALT_OKUMA_ONEKLERI) or op in SALT_OKUMA_OPS


_MUSTERI_KIMLIK_ALANLARI = ("customer", "customer_name", "id")


def _musteri_duzeyi_karari(kesim: Kesim, girdi: Mapping, op: str) -> tuple[bool, str]:
    """create/update_customer vb. Hedef kimlik alanlarının (customer, customer_name, id)
    HER BİRİ sınanır: UUID/'all' → red, marka → red, dolu alanlar birbirini tutmuyorsa →
    red. `name` yeni ad alanıdır: hedef kimlik yerine geçmez (yalnız create_customer'da
    oluşturulan kaydın adıdır), yalnız "yeni ad marka mı" diye sınanır.
    add_customer_note + board='ads' marka için de geçer."""
    degerler = [girdi[k].strip() for k in _MUSTERI_KIMLIK_ALANLARI
                if isinstance(girdi.get(k), str) and girdi[k].strip()]
    if op == "create_customer" and not degerler and isinstance(girdi.get("name"), str):
        degerler = [girdi["name"].strip()] if girdi["name"].strip() else []
    belirsiz = not degerler or any(_UUID_RE.match(d) or ad_norm(d) == "all" for d in degerler)
    if belirsiz or len({ad_norm(d) for d in degerler}) > 1:
        return True, (f"kesim aktif: '{op}' müşterisi adla, tutarlı biçimde belirlenemedi "
                      "(kimlik/'all'/boş ya da alanlar çelişiyor) — reddedildi")
    if op == "add_customer_note" and _ads_panosu(girdi):
        return IZINLI
    for deger in [*degerler, girdi.get("name")]:
        marka = _marka_musterisi(kesim, deger)
        if marka is not None:
            return True, _red_metni(kesim, marka, f"'{deger}' müşteri kaydı yazımı")
    return IZINLI


def _toplu_ogeler(girdi: Mapping) -> list[dict]:
    """Liste alanlarındaki öğeler; dize öğe görev kimliği sayılır (ids=[...]).
    Üst düzey alanlar (board vb.) öğeye uygulanır."""
    ortak = {k: v for k, v in girdi.items() if not isinstance(v, (list, Mapping))}
    ogeler: list[dict] = []
    for deger in girdi.values():
        if isinstance(deger, Mapping):
            ogeler += _toplu_ogeler(deger)
        for x in deger if isinstance(deger, list) else []:
            if isinstance(x, Mapping):
                ogeler.append({**ortak, **x})
            elif isinstance(x, str) and x.strip():
                ogeler.append({**ortak, "id": x})
    return ogeler


def _toplu_karar(kesim: Kesim, girdi: Mapping) -> tuple[bool, str]:
    """bulk_*: her öğe ayrı sınanır; biri reddedilirse bütün işlem red."""
    ogeler = _toplu_ogeler(girdi)
    if not ogeler:
        return True, "kesim aktif ve toplu işlemde sınanacak öğe yok — reddedildi"
    for oge in ogeler:
        karar = _toplu_oge_karari(kesim, oge)
        if karar[0]:
            return True, f"toplu işlemin bir öğesi reddedildi — {karar[1]}"
    return IZINLI


def _toplu_oge_karari(kesim: Kesim, oge: Mapping) -> tuple[bool, str]:
    """Kimlikli öğe → SEO kimliği + görev kimlikli kural (+ müşterisi varsa müşteri kararı);
    kimliksiz (oluşturan) öğe → oluşturma kuralı."""
    musterili = bool(oge.get("customer") or oge.get("customer_name"))
    if not _kimlikler(oge):
        return _olusturma_karari(kesim, oge, True) if musterili else \
            _gorev_kimlikli_karari(kesim, oge, "bulk")
    for karar in (_seo_kimligi_karari(kesim, oge), _gorev_kimlikli_karari(kesim, oge, "bulk")):
        if karar[0]:
            return karar
    return _olusturma_karari(kesim, oge, True) if musterili else IZINLI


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


def _kimlikler(girdi: Mapping) -> list[str]:
    return [girdi[k].strip().lower() for k in _KIMLIK_ALANLARI
            if isinstance(girdi.get(k), str) and girdi[k].strip()]


def _seo_kimligi_karari(kesim: Kesim, girdi: Mapping) -> tuple[bool, str]:
    """liste modu: kimlik alanlarından HERHANGİ biri seo_gorev_kimlikleri'nde → red."""
    seo = [k for k in _kimlikler(girdi) if k in kesim.seo_gorevleri]
    if not seo:
        return IZINLI
    return True, (f"kesim {kesim.kesim_tarihi}: görev {seo[0]} kesim dökümündeki SEO "
                  "görevlerinden (seo_gorev_kimlikleri); Mac tarafı yazamaz — iş sunucu "
                  "Asistanı'nda")


def _liste_karari(kesim: Kesim, girdi: Mapping, op: str) -> tuple[bool, str]:
    """liste modu: kimlik alanlarından HERHANGİ biri SEO listesinde → red."""
    if op == "update_recurring_template":
        return True, ("kesim aktif (liste modu): şablon kimlikleri görev listesinde yer almaz, "
                      "update_recurring_template her zaman reddedilir")
    karar = _seo_kimligi_karari(kesim, girdi)
    if karar[0]:
        return karar
    if _kimlikler(girdi) or op == "stop_timer":
        return IZINLI
    musteri = girdi.get("customer")
    if isinstance(musteri, str) and musteri.strip() and not _UUID_RE.match(musteri.strip()) \
            and ad_norm(musteri) != "all":
        return IZINLI  # marka müşterisi ise üstte zaten reddedildi
    return True, "kesim aktif (liste modu) ve görev kimliği/müşteri girdide yok — reddedildi"


def _gorev_kimlikli_karari(kesim: Kesim, girdi: Mapping, op: str) -> tuple[bool, str]:
    if op in ("log_time", "start_timer") and not _kimlikler(girdi) and _ads_panosu(girdi):
        return IZINLI  # reklam süresi / zamanlayıcı (görevsiz, board='ads')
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


def _crm_islem_karari(kesim: Kesim, girdi: Mapping, op: str, crm: bool) -> tuple[bool, str]:
    if op in OLUSTURMA_OPS:
        return _olusturma_karari(kesim, girdi, crm)
    if op in GOREV_KIMLIKLI_OPS:
        return _gorev_kimlikli_karari(kesim, girdi, op)
    if op.startswith("bulk_"):
        return _toplu_karar(kesim, girdi)
    if op in SEO_DISI_YAZMA_OPS or (op in SOHBET_OPS and _ads_panosu(girdi)):
        return IZINLI
    if op in SOHBET_OPS:
        return True, (f"kesim {kesim.kesim_tarihi}: '{op}' yalnız board='ads' ile yazılabilir "
                      "(SEO panosu ya da pano belirtilmemiş) — reddedildi")
    if op in SEO_YAZMA_OPS:
        return True, (f"kesim {kesim.kesim_tarihi}: '{op}' bir SEO yazımıdır; kesimden sonra "
                      "Mac tarafı yapamaz — iş sunucu Asistanı'nda")
    if op in MUSTERI_DUZEYI_OPS:
        return _musteri_duzeyi_karari(kesim, girdi, op)
    return True, (f"kesim {kesim.kesim_tarihi}: bilinmeyen AdsCRM yazma işlemi '{op}' "
                  "(salt okuma listesinde değil) — güvenli tarafta reddedildi; iş sunucu "
                  "Asistanı'nda ya da kural kesim_guard.py'ye eklenir")


def crm_yazma_engelli(tool_name: str, tool_input, *,
                      ek_sunucular: Iterable[str] = ()) -> tuple[bool, str]:
    """Oluşturma işlemleri sunucu adından bağımsız (karar müşteriye bağlı). CRM
    sunucusunda KAPALI BAŞARISIZLIK: salt okuma izinli; oluşturma → müşteri, görev
    kimlikli → mod, bulk_* → her öğe; bilinmeyen her yazma → red. UUID önekli her
    sunucuda (liste modu) girdideki bir kimlik SEO listesindeyse işlem adından bağımsız red."""
    eslesme = _ARAC_RE.match(tool_name) if isinstance(tool_name, str) else None
    if eslesme is None:
        return IZINLI
    sunucu, op = eslesme.groups()
    girdi = tool_input if isinstance(tool_input, Mapping) else {}
    crm = _crm_sunucusu_mu(sunucu, op, tuple(ek_sunucular))
    uuid_kimlikli = bool(_UUID_SUNUCU_RE.fullmatch(sunucu)) and bool(_kimlikler(girdi))
    if (not crm and op not in OLUSTURMA_OPS and not uuid_kimlikli) or _salt_okuma_mi(op):
        return IZINLI
    kesim, hata = _durum()
    if hata is not None:
        return hata
    if kesim is None:
        return IZINLI
    karar = _seo_kimligi_karari(kesim, girdi) if (crm or uuid_kimlikli) else IZINLI
    if karar[0] or (not crm and op not in OLUSTURMA_OPS):
        return karar
    return _crm_islem_karari(kesim, girdi, op, crm)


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
