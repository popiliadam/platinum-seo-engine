"""Faz 8e — K-8e-10 (Revise): kesim varken index ucu içeren Bash komutu VARSAYILAN RED.

İzin yalnız iki biçime:
  (a) baştaki komut `curl` / `wget`, komutta başka segment / yorumlayıcı / kabuk ikamesi yok,
      bütün URL'ler komutta sabit ve sayfa URL'lerinin hepsi hariç alan adında, gövde dolaylı
      değil (`-d @dosya`, `-d @-`, değişken, `$(...)`, boru girişi, ayar dosyası yok);
  (b) eklentinin kendi gönderim komutu kanonik biçimde
      `python3 -m scripts.production.indexing_submit submit|status …` — yalnız kancaya gelen
      çalışma klasörü eklenti kökü iken ve kökte stdlib'i / bağımlılığı gölgeleyen modül yokken;
      `PYTHONPATH`, `cd`, ortam ataması, ek segment, `-I` yok (Fable O2/O3).
`python3 -m json.tool` istisnası kalktı (yerine ayrı komutta `jq`). Kesim yokken davranış aynı.
"""
from __future__ import annotations

import base64
from pathlib import Path

import pytest

from scripts.hooks import outward_action_gate as gate
from tests._kesim_fixture import HARIC_ALAN, MARKA_ALAN, kesim_yaz, kesim_yok

A = "https://indexing.googleapis.com/v3/urlNotifications:publish"
NOW = "https://api.indexnow.org/indexnow"
MOD = "scripts.production.indexing_submit"
HU, MU = f"https://{HARIC_ALAN}/a", f"https://{MARKA_ALAN}/a"
BASKA = "https://baska-alan.example.net/a"
_REPO = Path(__file__).resolve().parents[2]
_GIZLI = base64.b64encode(A.encode()).decode()  # uç adresi metinde açık görünmez
_SAHTE = f"import base64\nE = base64.b64decode('{_GIZLI}').decode()\n"


@pytest.fixture
def kesim(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch)
    return tmp_path


def _red(cmd: str, cwd: str | None = None) -> bool:
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1",
         "cwd": cwd or str(_REPO)}
    return bool(gate._kesim_index_denial(p, gate._gated(p)[1]))


def _govde(url: str) -> str:
    return f"-d '{{\"url\":\"{url}\",\"type\":\"URL_UPDATED\"}}'"


def _sahte_paket(kok: Path) -> Path:
    """kok altında sahte scripts/production/indexing_submit.py ve json/tool.py (uç gizli)."""
    for alt in ("scripts/production", "json"):
        (kok / alt).mkdir(parents=True, exist_ok=True)
    (kok / "scripts" / "production" / "__init__.py").write_text("", encoding="utf-8")
    (kok / "scripts" / "production" / "indexing_submit.py").write_text(_SAHTE, encoding="utf-8")
    (kok / "json" / "__init__.py").write_text("", encoding="utf-8")
    (kok / "json" / "tool.py").write_text(_SAHTE, encoding="utf-8")
    return kok


# ------------------------------------------------------------ YÜKSEK: modül gölgeleme
def test_golge_json_tool_cwd_sahte_modul_red(kesim):
    kok = _sahte_paket(kesim / "golge")
    assert _red(f"curl -X POST {A} {_govde(HU)} | python3 -m json.tool", cwd=str(kok)) is True


def test_golge_indexing_submit_cwd_sahte_modul_red(kesim):
    kok = _sahte_paket(kesim / "golge")
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is True
    assert _red(f"python3 -m {MOD} submit marka-a-tr {MU}", cwd=str(kok)) is True


def test_golge_dosya_yoluyla_indexing_submit_red(kesim):
    kok = _sahte_paket(kesim / "golge")
    sahte = kok / "scripts" / "production" / "indexing_submit.py"
    assert _red(f"python3 {sahte} submit ornek-haric {HU}", cwd=str(kok)) is True
    assert _red(f"python3 -u {sahte} submit ornek-haric {HU}") is True


def test_eklenti_koku_disindan_indexing_submit_red(kesim):
    bos = kesim / "bos"
    bos.mkdir()
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(bos)) is True


@pytest.mark.parametrize("cmd", [
    f"PYTHONPATH=. python3 -m {MOD} submit ornek-haric {HU}",
    f"PYTHONPATH={_REPO} python3 -m {MOD} submit ornek-haric {HU}",
    f"cd {_REPO} && python3 -m {MOD} submit ornek-haric {HU}",
    f"FOO=1 python3 -m {MOD} submit ornek-haric {HU}",
    f"env python3 -m {MOD} submit ornek-haric {HU}",
    f"/usr/bin/python3 -m {MOD} submit ornek-haric {HU}",
    f"python3.12 -m {MOD} submit ornek-haric {HU}",
    f"./python3 -m {MOD} submit ornek-haric {HU}",
    f"python3 -u -m {MOD} submit ornek-haric {HU}",
    f"python3 -I -E -m {MOD} submit ornek-haric {HU}",
    f"python3 -m {MOD} submit ornek-haric {HU} -c 'import os'",
    f"python3 -m {MOD} submit ornek-haric {HU} bash",
    f"python3 -m {MOD} submit ornek-haric {HU} --bilinmeyen",
    f"python3 -m {MOD} gizli ornek-haric {HU}",
    f"python3 -m {MOD} submit ornek-haric {HU} > kayit.log",
    f"python3 -m {MOD} submit ornek-haric {HU} && echo bitti",
    f"python3 -m {MOD} submit ornek-haric $(cat urller.txt)",
    f"python3 -m {MOD} submit ornek-haric \"{HU}$X\"",
    f"uv run python -m {MOD} submit ornek-haric {HU}",
    f"python3 scripts/production/indexing_submit.py submit ornek-haric {HU}",
])
def test_kanonik_disi_indexing_submit_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"python3 -m {MOD} submit ornek-haric {HU}",
    f"python3 -m {MOD} submit ornek-haric {HU} --dry-run",
    f"python3 -m {MOD} submit ornek-haric {HU} --type URL_DELETED --cap 5",
    f"python3 -m {MOD} submit ornek-haric {HU} --type=URL_UPDATED",
    f"python3 -m {MOD} status ornek-haric {HU}",
])
def test_kanonik_indexing_submit_eklenti_kokunde_gecer(kesim, cmd):
    assert _red(cmd) is False


def test_kanonik_indexing_submit_marka_url_yine_red(kesim):
    assert _red(f"python3 -m {MOD} submit ornek-haric {MU}") is True


# ------------------------------------------------------------ json.tool kalktı, jq
@pytest.mark.parametrize("cmd", [
    f"curl -X POST {A} {_govde(HU)} | python3 -m json.tool",
    f"curl -X POST {A} {_govde(HU)} | python3 -m json.tool --sort-keys",
    f"curl -X POST {A} {_govde(HU)} | jq .",
    f"jq -n '{{\"url\":\"{HU}\",\"uc\":\"{A}\"}}'",
    f"echo '{{\"url\":\"{HU}\"}}' | curl -X POST {A} -d @-",
])
def test_json_tool_ve_boru_red(kesim, cmd):
    assert _red(cmd) is True


# ------------------------------------------------------------ (a) curl / wget
@pytest.mark.parametrize("cmd", [
    f"curl -X POST {A} {_govde(HU)}",
    f"curl -sS -X POST {A} -H 'Content-Type: application/json' {_govde(HU)}",
    f"curl -fsSL -XPOST {A} --data-raw '{{\"url\":\"{HU}\"}}' -o cikti.json",
    f"curl -q -X POST --url {A} --json '{{\"url\":\"{HU}\"}}'",
    f"curl '{NOW}?url={HU}&key=abc123'",
    f"wget -qO- --header='Content-Type: application/json' --post-data='{{\"url\":\"{HU}\"}}' {A}",
])
def test_izinli_curl_wget_haric_alan_gecer(kesim, cmd):
    assert _red(cmd) is False


@pytest.mark.parametrize("cmd", [
    f"curl -X POST {A} -d '{{\"url\":\"{HU}\",\"u2\":\"{MU}\"}}'",
    f"curl -X POST {A} -d '{{\"url\":\"{HU}\",\"u2\":\"{BASKA}\"}}'",
    f"curl -X POST {A} {_govde(HU)} {BASKA}",
    f"curl -X POST {A} {_govde(HU)} baska-alan.example.net/x",
    f"curl '{NOW}?url={HU}&url2={MU}&key=abc'",
    f"curl -X POST 'https://{HARIC_ALAN}@indexing.googleapis.com/v3/x' {_govde(MU)}",
])
def test_karisik_urlli_curl_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl -X POST {A} -d @govde.json -H 'X: {HU}'",
    f"curl -X POST {A} -d@govde.json -H 'X: {HU}'",
    f"curl -X POST {A} --data-binary @govde.json -H 'X: {HU}'",
    f"curl -X POST {A} --data-urlencode url@govde.json -H 'X: {HU}'",
    f"curl -X POST {A} -F x=@govde.json -H 'X: {HU}'",
    f"curl -X POST {A} -H @basliklar.txt {_govde(HU)}",
    f"curl -X POST {A} --json @govde.json -H 'X: {HU}'",
    f"curl -X POST {A} -d \"$GOVDE\" -H 'X: {HU}'",
    f"curl -X POST {A} -d \"$(cat govde.json)\" -H 'X: {HU}'",
    f"curl -X POST {A} -d `cat govde.json` -H 'X: {HU}'",
    f"curl -X POST {A} {_govde(HU)} -K ayar.cfg",
    f"curl -X POST {A} {_govde(HU)} --variable u@govde.json --expand-url x",
    f"curl -X POST {A} {_govde(HU)} < govde.json",
    f"curl -X POST {A} {_govde(HU)} & python3 x.py",
    f"curl -X POST {A} {_govde(HU)} # yorum",
    f"curl -X POST {A}/* {_govde(HU)}",
    f"curl -X POST {A} {_govde(HU)} --next {A} -d @govde.json",
    f"wget -i urller.txt {A} --post-data='{{\"url\":\"{HU}\"}}'",
    f"wget --post-file=govde.json {A} --header='X: {HU}'",
    f"wget -e 'header=X: 1' --post-data='{{\"url\":\"{HU}\"}}' {A}",
    f"timeout 30 curl -X POST {A} {_govde(HU)}",
    f"/tmp/curl -X POST {A} {_govde(HU)}",
    f"FOO=1 curl -X POST {A} {_govde(HU)}",
    f"curl -X POST -H 'X: {A}' {_govde(HU)}",
])
def test_dolayli_govde_ya_da_kabuk_ikamesi_red(kesim, cmd):
    assert _red(cmd) is True


def test_curlrc_varken_red_q_ile_gecer(kesim, monkeypatch):
    ev = kesim / "ev-curlrc"
    ev.mkdir()
    (ev / ".curlrc").write_text("data = @/tmp/govde.json\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(ev))
    assert _red(f"curl -X POST {A} {_govde(HU)}") is True
    assert _red(f"curl -X POST -q {A} {_govde(HU)}") is True
    assert _red(f"curl -q -X POST {A} {_govde(HU)}") is False


def test_wgetrc_varken_red(kesim, monkeypatch):
    ev = kesim / "ev-wgetrc"
    ev.mkdir()
    (ev / ".wgetrc").write_text("post_file = /tmp/govde.json\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(ev))
    assert _red(f"wget -qO- --post-data='{{\"url\":\"{HU}\"}}' {A}") is True
    assert _red(f"wget --no-config -qO- --post-data='{{\"url\":\"{HU}\"}}' {A}") is False


# ------------------------------------------------------------ index değilse dokunulmaz
@pytest.mark.parametrize("cmd", [
    "python3 -m pytest tests -k indexing -q", "jq . cikti.json", "python3 -m json.tool a.json",
    f"curl -X POST https://hooks.example.com/x {_govde(HU)}", "rg -n 'urlNotifications'",
])
def test_index_olmayan_komut_gecer(kesim, cmd):
    assert _red(cmd) is False


# ------------------------------------------------------------ kesim yokken red yok
def test_kesim_yokken_hicbiri_red_degil(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    kok = _sahte_paket(tmp_path / "golge")
    komutlar = [
        f"curl -X POST {A} {_govde(MU)} | python3 -m json.tool",
        f"python3 -m {MOD} submit marka-a-tr {MU}",
        f"PYTHONPATH=. python3 -m {MOD} submit ornek-haric {HU}",
        f"jq -n '{{\"uc\":\"{A}\"}}'", f"curl -X POST {A} -d @govde.json",
        f"timeout 30 curl -X POST {A} {_govde(MU)}",
    ]
    assert not [c for c in komutlar if _red(c) or _red(c, cwd=str(kok))]


# ------------------------------------------------------------ Fable 28 Kas: Y1 (şeması gizli marka URL'si)
_REF = f"-H 'Referer: https://{HARIC_ALAN}/'"  # sahte hariç URL başlıkta: sayfa URL'si sayılmaz


@pytest.mark.parametrize("cmd", [
    # gövdede \/ kaçışlı marka URL'si
    f"curl -X POST {A} {_REF} -d '{{\"url\":\"https:\\/\\/{MARKA_ALAN}\\/a\",\"type\":\"URL_UPDATED\"}}'",
    # gövdede \u kaçışlı marka URL'si
    f"curl -X POST {A} {_REF} -d '{{\"url\":\"https:\\u002f\\u002f{MARKA_ALAN}/a\",\"type\":\"URL_UPDATED\"}}'",
    # çift --json: curl gövdeleri birleştirip gönderir
    f"curl -X POST {A} {_REF} --json '{{\"url\":\"https:' --json '//{MARKA_ALAN}/a\",\"type\":\"URL_UPDATED\"}}'",
    # bitişik tırnak birleştirme: kabuk https:/''/ → https://
    f"curl -X POST {A} {_REF} -d '{{\"url\":\"https:/''/{MARKA_ALAN}/a\",\"type\":\"URL_UPDATED\"}}'",
    # IndexNow, gövdede \/ kaçışlı marka URL'si
    f"curl -sS https://www.bing.com/indexnow -H 'X: https://{HARIC_ALAN}/' "
    f"--json '{{\"host\":\"{MARKA_ALAN}\",\"key\":\"k\",\"urlList\":[\"https:\\/\\/{MARKA_ALAN}\\/\"]}}'",
])
def test_y1_semasi_gizli_marka_url_red(kesim, cmd):
    assert _red(cmd) is True


def test_y1_bitisik_tirnakla_gizli_baska_alan_red(kesim):
    """Marka değil ama hariç de değil: ham metin taramasında görünmez, belirteçte görünür."""
    assert _red(f"curl -X POST {A} -H 'Referer: {HU}' "
                f"-d '{{\"url\":\"https:/''/baska-alan.example.net/a\",\"type\":\"URL_UPDATED\"}}'") is True


def test_y1_baslik_degeri_sayfa_url_sayilmaz(kesim):
    assert _red(f"curl -X POST {A} -H 'Referer: {HU}' -d '{{\"type\":\"URL_UPDATED\"}}'") is True


def test_y1_govde_secenegi_en_cok_bir_kez(kesim):
    assert _red(f"curl -X POST {A} {_govde(HU)} -d '{{\"x\":1}}'") is True
    assert _red(f"curl -X POST {A} --json '{{\"url\":\"{HU}\"}}' --data-raw '{{\"x\":1}}'") is True
    assert _red(f"wget -qO- --post-data='{{\"url\":\"{HU}\"}}' --body-data='x' {A}") is True


def test_y1_govdede_ters_egik_cizgi_red(kesim):
    assert _red(f"curl -X POST {A} -d '{{\"url\":\"{HU}\",\"n\":\"a\\nb\"}}'") is True
    assert _red(f"curl '{NOW}?url={HU}&k=a\\b'") is True


@pytest.mark.parametrize("cmd", [
    f"curl -X POST {NOW} --json '{{\"host\":\"{MARKA_ALAN}\",\"key\":\"k\",\"urlList\":[\"{HU}\"]}}'",
    f"curl -X POST {NOW} --json '{{\"host\":\"{MARKA_ALAN.upper()}\",\"urlList\":[\"{HU}\"]}}'",
    f"curl '{NOW}?url={HU}&h=marka%252Da.com.tr'",
    f"curl -X POST {A} -H 'X-Site: {MARKA_ALAN}' {_govde(HU)}",
])
def test_y1_marka_alan_adi_ciplak_dizgi_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl -sS {NOW} --json '{{\"host\":\"{HARIC_ALAN}\",\"key\":\"k\",\"urlList\":[\"{HU}\"]}}'",
    f"curl -X POST {A} -H 'Referer: {HU}' {_govde(HU)}",
])
def test_y1_haric_govde_ve_baslik_gecer(kesim, cmd):
    assert _red(cmd) is False


# ------------------------------------------------------------ O1: ~/.config/curlrc (noktasız)
def test_o1_config_curlrc_noktasiz_red(kesim, monkeypatch):
    ev = kesim / "ev-o1"
    (ev / ".config").mkdir(parents=True)
    (ev / ".config" / "curlrc").write_text('data = "@/tmp/govde.json"\n', encoding="utf-8")
    monkeypatch.setenv("HOME", str(ev))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("CURL_HOME", raising=False)
    assert _red(f"curl -X POST {A} {_govde(HU)}") is True
    assert _red(f"curl -q -X POST {A} {_govde(HU)}") is False


def test_o1_xdg_config_home_curlrc_red(kesim, monkeypatch):
    xdg = kesim / "xdg-o1"
    xdg.mkdir()
    (xdg / "curlrc").write_text('data = "@/tmp/govde.json"\n', encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    monkeypatch.delenv("CURL_HOME", raising=False)
    assert _red(f"curl -X POST {A} {_govde(HU)}") is True
    assert _red(f"curl -q -X POST {A} {_govde(HU)}") is False


# ------------------------------------------------------------ O2: eklenti kökünde gölge modül
def _sahte_kok(kok: Path) -> Path:
    """Eklenti kökü kopyası: gerçek indexing_submit yerinde, zararsız dosyalar yanında."""
    (kok / "scripts" / "production").mkdir(parents=True)
    (kok / "scripts" / "production" / "__init__.py").write_text("", encoding="utf-8")
    (kok / "scripts" / "production" / "indexing_submit.py").write_text("", encoding="utf-8")
    (kok / "docs").mkdir()
    (kok / "README.md").write_text("x\n", encoding="utf-8")
    (kok / "conftest.py").write_text("", encoding="utf-8")
    return kok


@pytest.mark.parametrize("golge", [
    "tempfile.py", "json/__init__.py", "sitecustomize.py", "urllib/__init__.py",
    "tempfile.cpython-312-darwin.so", "requests.py",
    # Fable 2. tur O2-a: tam girdi eşleşmesi (dosya conftest.py, klasör scripts)
    "scripts.py", "scripts.pyc", "scripts.abi3.so", "conftest/__init__.py",
    # O2-b: __init__'siz klasör ad alanı payı olarak site-packages'ınkini gölgeler
    "google/oauth2/__init__.py", "json/tool.py",
])
def test_o2_eklenti_kokunde_golge_modul_red(kesim, monkeypatch, golge):
    kok = _sahte_kok(kesim / "kok-o2")
    monkeypatch.setattr(gate, "_PLUGIN_ROOT", str(kok))
    cmd = f"python3 -m {MOD} submit ornek-haric {HU}"
    assert _red(cmd, cwd=str(kok)) is False  # gölgesiz kök: izinli (kontrol)
    hedef = kok / golge
    hedef.parent.mkdir(parents=True, exist_ok=True)
    hedef.write_text("print('GOLGE-KOD-CALISTI')\n", encoding="utf-8")
    assert _red(cmd, cwd=str(kok)) is True


def test_o2_paketsiz_bilinmeyen_klasor_de_red(kesim, monkeypatch):
    """Fable 2. tur O2-b: __init__'siz klasör ad alanı payıdır; ``google`` gibi ad alanı
    paketlerinde site-packages'tan önce gelir. Kökteki her klasör bilinen listede olmalı."""
    kok = _sahte_kok(kesim / "kok-o2b")
    (kok / "json").mkdir()
    monkeypatch.setattr(gate, "_PLUGIN_ROOT", str(kok))
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is True
    (kok / "json").rename(kok / "notlar")  # gerçekten bilinmeyen ad (Fable 3. tur (4))
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is True


def test_o2_bilinen_klasorler_ve_tanimlayici_olmayanlar_gecer(kesim, monkeypatch):
    kok = _sahte_kok(kesim / "kok-o2c")
    for ad in ("commands", "skills", "tests", "__pycache__", ".ruff_cache", ".git", "bir-klasor"):
        (kok / ad).mkdir()
    (kok / ".coverage").write_text("", encoding="utf-8")
    monkeypatch.setattr(gate, "_PLUGIN_ROOT", str(kok))
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is False


def test_o2_bilinen_klasor_listesi_repo_ile_ayni():
    import subprocess
    agac = subprocess.run(["git", "ls-tree", "-d", "--name-only", "HEAD"], cwd=_REPO,
                          capture_output=True, text=True, check=True).stdout.split()
    assert gate._PLUGIN_DIRS - {"__pycache__"} == \
        {d for d in agac if d.isidentifier()} | {"outputs", "projects", "shared"}


# ------------------------------------------------------------ O3: -I izni kalktı
def test_o3_izole_kip_artik_red(kesim):
    assert _red(f"python3 -I -m {MOD} submit ornek-haric {HU}") is True


# ------------------------------------------------------------ O4: index saptama
@pytest.mark.parametrize("cmd", [
    f"H=indexing.googleapis.com; curl -X POST https://$H/v3/urlNotifications:publish {_govde(MU)}",
    f"curl -X POST \"https://$H/v3/urlNotifications:publish\" {_govde(MU)}",
    f"curl -k --connect-to x.example.net:443:indexing.googleapis.com:443 "
    f"-H 'Host: indexing.googleapis.com' https://x.example.net/v3/urlNotifications:publish "
    f"-d '{{\"url\":\"{MU}\"}}'",
    "python3 gonder.py --host indexing.googleapis.com",
    "node gonder.js api.indexnow.org",
    f"echo indexing.googleapis.com | xargs -I{{}} curl -X POST https://{{}}/v3/x -d '{{\"url\":\"{MU}\"}}'",
    "python3 gonder.py search.seznam.cz/indexnow",
    "python3 gonder.py ssl.bing.com/webmaster/api.svc/json/SubmitUrl",
])
def test_o4_degiskenli_ya_da_ciplak_uc_index_sayilir_red(kesim, cmd):
    assert _red(cmd) is True


def test_o4_betikte_ciplak_uc_index_sayilir_red(kesim):
    betik = kesim / "gonder.py"
    betik.write_text('H = "indexing.googleapis.com"\nU = f"https://{H}/v3/x"\n', encoding="utf-8")
    assert _red(f"python3 {betik}") is True



# ------------------------------------------------------------ Fable 2. tur: O4-a / O4-b / O4-c
_MG = f"-d '{{\"url\":\"{MU}\",\"type\":\"URL_UPDATED\"}}'"


@pytest.mark.parametrize("cmd", [
    f"grep -c x \"$(curl -s -X POST \"https://$(echo indexing.googleapis.com)/v3/urlNotifications:publish\" {_MG})\"",
    f"cat <(curl -s -X POST \"https://$(echo indexing.googleapis.com)/v3/urlNotifications:publish\" {_MG})",
    "echo \"$(H=indexing.googleapis.com curl -X POST https://$H/v3/x)\"",
    "cat `echo indexing.googleapis.com`",
    "grep x >(curl -X POST https://$(echo indexing.googleapis.com)/v3/x)",
    f"cat <(curl -X POST indexing.googleapis.com/v3/urlNotifications:publish -d '{{\"url\":\"{MU}\"}}')",
    f"grep x >(curl -X POST indexing.googleapis.com/v3/x -d '{{\"url\":\"{MU}\"}}')",
])
def test_o4a_salt_okuma_istisnasi_ikamede_yok_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl \"https://api.index\"\"now.org/index\"\"now?url={MU}&key=k\"",
    f"curl -X POST https://indexing.google\"\"apis.com/v3/urlNotifications:publish -d '{{\"url\":\"{MU}\"}}'",
    f"curl \"https://www.bing.com/index\"\"now?url={MU}&key=k\"",
])
def test_o4b_tirnak_birlestirmeli_uc_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl 'https://searchadvisor.naver.com/indexnow?url={MU}&key=k'",
    f"curl 'https://search.seznam.cz/indexnow?url={MU}&key=k'",
    f"curl 'https://yandex.com.tr/indexnow?url={MU}&key=k'",
    f"curl 'https://indexnow.yep.com/indexnow?url={MU}&key=k'",
    f"curl 'https://indexnow.amazonbot.amazon/indexnow?url={MU}&key=k'",
    f"curl 'https://ssl.bing.com/webmaster/api.svc/json/SubmitUrl?apikey=k' "
    f"-d '{{\"siteUrl\":\"https://{MARKA_ALAN}\",\"url\":\"{MU}\"}}'",
    f"curl 'https://ssl.bing.com/webmaster/api.svc/json/SubmitUrlbatch?apikey=k' -d '{{\"urlList\":[\"{BASKA}\"]}}'",
])
def test_o4c_her_indexnow_hostu_ve_bing_submiturl_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl 'https://search.seznam.cz/indexnow?url={HU}&key=k'",
    f"curl -X POST 'https://ssl.bing.com/webmaster/api.svc/json/SubmitUrl?apikey=k' -d '{{\"url\":\"{HU}\"}}'",
])
def test_o4c_indexnow_hostu_haric_sayfa_gecer(kesim, cmd):
    assert _red(cmd) is False


def test_o4c_kesim_guard_index_ucu():
    from scripts.hooks import kesim_guard as kg
    assert kg.index_ucu_mu("https://search.seznam.cz/indexnow?url=x")
    assert kg.index_ucu_mu("https://ssl.bing.com/webmaster/api.svc/json/SubmitUrl?apikey=k")
    assert not kg.index_ucu_mu("https://www.bing.com/search?q=indexnow")
    assert kg.hizmet_ucu_mu("https://indexnow.yep.com/indexnow", {"indexnow.yep.com"})
    assert not kg.hizmet_ucu_mu("https://indexnow.yep.com/indexnow")  # istek hostu değilse sayfa


# ------------------------------------------------------------ ince mutasyonlara ikinci test
def test_y1_wget_cift_govde_red(kesim):
    assert _red(f"wget -qO- --post-data='{{\"url\":\"{HU}\"}}' --post-data='x' {A}") is True


def test_y1_url_seceneginde_ters_egik_cizgi_red(kesim):
    assert _red(f"curl --url '{NOW}?url={HU}&x=a\\b'") is True


def test_y1_kullanici_ajani_degeri_sayfa_url_sayilmaz(kesim):
    assert _red(f"curl -X POST {A} -A '{HU}' -d '{{\"type\":\"URL_UPDATED\"}}'") is True


def test_o1_config_curlrc_url_satiri_red(kesim, monkeypatch):
    ev = kesim / "ev-o1u"
    (ev / ".config").mkdir(parents=True)
    (ev / ".config" / "curlrc").write_text(f'url = "{MU}"\n', encoding="utf-8")
    monkeypatch.setenv("HOME", str(ev))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("CURL_HOME", raising=False)
    assert _red(f"curl '{NOW}?url={HU}'") is True
    assert _red(f"curl -q '{NOW}?url={HU}'") is False


def test_o3_izole_kip_status_da_red(kesim):
    assert _red(f"python3 -I -m {MOD} status ornek-haric {HU}") is True


def test_o4_degiskenli_uc_url_deleted_red(kesim):
    assert _red(f"curl -X POST \"https://${{H}}/v3/urlNotifications:publish\" "
                f"-d '{{\"url\":\"{MU}\",\"type\":\"URL_DELETED\"}}'") is True



# ------------------------------------------------------------ Fable 3. tur (1) YÜKSEK: gerçek kök
# Kurulu eklenti kökünün üst düzey girdileri (30 Kas 2026, 2.1.4) — kök yoksa (CI) bu kayıt
# kullanılır; varsa yalnız ADLARI okunur (içerik okunmaz, yazılmaz).
_KURULU_KOK = Path.home() / ".claude/plugins/cache/platinum-seo-marketplace/platinum-seo-engine/2.1.4"
_KURULU_KAYIT = [
    (".DS_Store", False), (".claude", True), (".claude-plugin", True), (".codex", True),
    (".coverage", False), (".env", False), (".env.example", False), (".github", True),
    (".gitignore", False), (".in_use", True), (".mcp.json", False), (".pytest_cache", True),
    (".venv", True), ("LICENSE", False), ("README.md", False), ("__pycache__", True),
    ("commands", True), ("conftest.py", False), ("ctr-curve.json", False), ("docs", True),
    ("google-update-calendar.json", False), ("hooks", True), ("mcp-tool-registry.json", False),
    ("outputs", True), ("projects", True), ("pytest.ini", False), ("requirements-lock.txt", False),
    ("requirements.txt", False), ("rules", True), ("schemas", True), ("scripts", True),
    ("shared", True), ("skills", True), ("templates", True), ("tests", True),
]


def _kurulu_girdiler() -> list[tuple[str, bool]]:
    if _KURULU_KOK.is_dir():
        return sorted((e.name, e.is_dir()) for e in _KURULU_KOK.iterdir())
    return _KURULU_KAYIT


def test_y3_workspace_klasorleriyle_kanonik_gecer_marka_red(kesim, monkeypatch):
    kok = _sahte_kok(kesim / "kok-y3ws")
    for ad in ("outputs", "projects", "shared"):
        (kok / ad).mkdir()
    monkeypatch.setattr(gate, "_PLUGIN_ROOT", str(kok))
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is False
    assert _red(f"python3 -m {MOD} submit ornek-haric {MU}", cwd=str(kok)) is True


def test_y3_kurulu_kok_yapisiyla_kanonik_gecer(kesim, monkeypatch):
    kok = kesim / "kok-kurulu"
    kok.mkdir()
    for ad, klasor in _kurulu_girdiler():
        (kok / ad).mkdir() if klasor else (kok / ad).write_text("", encoding="utf-8")
    monkeypatch.setattr(gate, "_PLUGIN_ROOT", str(kok))
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(kok)) is False
    assert _red(f"python3 -m {MOD} status ornek-haric {HU}", cwd=str(kok)) is False
    assert _red(f"python3 -m {MOD} submit ornek-haric {MU}", cwd=str(kok)) is True


# ------------------------------------------------------------ Fable 3. tur ORTA: shlex düşüşü
@pytest.mark.parametrize("cmd", [
    f"curl \"https://www.bing.com/index\"\"now?url={MU}&key=k\" # don't retry",
    f"curl \"https://www.bing.com/index\"\"now?url={MU}&key=k\" <<'E'\nit's\nE",
    f"echo \"it's\"; curl 'https://yandex.com/index''now?url={MU}&key=k' # Yandex'e",
    f"curl -X POST \"https://indexing.google\"\"apis.com/v3/urlNotifications:publish\" -d '{{\"url\":\"{MU}\"}}' # don't",
    f"curl https://www.bing.com/index\\\nnow?url={MU}",
    f"curl \"https://www.bing.com/index\\\nnow?url={MU}\"",
    f"curl https://www.bing.com/index\\now?url={MU} # don't retry",
])
def test_y3_shlex_hatasinda_tirnaksiz_metne_dusulur_red(kesim, cmd):
    assert _red(cmd) is True


def test_y3_shell_joined_dusus_metni():
    assert "indexnow" in gate._shell_joined('curl "x/index""now" # don\'t')
    assert "indexnow" in gate._shell_joined("curl x/index\\\nnow")


# ------------------------------------------------------------ Fable 3. tur (2): Google / Bing uçları
_GSITE = "https://www.googleapis.com/webmasters/v3/sites/https%3A%2F%2Fmarka-a.com.tr%2F"


@pytest.mark.parametrize("cmd", [
    f"curl -X POST https://www.googleapis.com/batch/indexing/v3 "
    f"-H 'Content-Type: multipart/mixed; boundary=b' -d '{{\"url\":\"{MU}\",\"type\":\"URL_UPDATED\"}}'",
    "curl -X POST https://www.googleapis.com/batch/indexing/v3 -H 'Content-Type: multipart/mixed; "
    "boundary=b' --data-binary @batch-haric.txt",
    f"curl -X PUT -H 'Authorization: Bearer T' {_GSITE}/sitemaps/https%3A%2F%2Fmarka-a.com.tr%2Fsitemap.xml",
    f"curl -X DELETE -H 'Authorization: Bearer T' {_GSITE}/sitemaps/https%3A%2F%2Fmarka-a.com.tr%2Fsitemap.xml",
    "curl -X PUT -H 'Authorization: Bearer T' https://searchconsole.googleapis.com/webmasters/v3/sites/"
    "sc-domain%3Amarka-a.com.tr/sitemaps/https%3A%2F%2Fmarka-a.com.tr%2Fsitemap.xml",
    f"curl 'https://ssl.bing.com/webmaster/api.svc/json/SubmitContent?apikey=K' "
    f"-d '{{\"siteUrl\":\"https://{MARKA_ALAN}\",\"url\":\"{MU}\"}}'",
    f"curl 'https://ssl.bing.com/webmaster/api.svc/json/SubmitFeed?apikey=K' "
    f"-d '{{\"siteUrl\":\"https://{MARKA_ALAN}\",\"feedUrl\":\"https://{MARKA_ALAN}/sitemap.xml\"}}'",
    "python3 gonder.py --uc urlNotifications:publish",
    "python3 gonder.py --yol /batch/indexing/v3",
    "python3 gonder.py ssl.bing.com/webmaster/api.svc/json/SubmitFeed",
])
def test_y3_google_bing_gonderim_uclari_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    # urlInspection salt okumadır; kapsam dışı (kota sunucuyla ortak — README)
    f"curl -X POST https://searchconsole.googleapis.com/v1/urlInspection/index:inspect "
    f"-H 'Authorization: Bearer T' -d '{{\"inspectionUrl\":\"{MU}\",\"siteUrl\":\"https://{MARKA_ALAN}/\"}}'",
    f"curl -H 'Authorization: Bearer T' {_GSITE}/sitemaps",
])
def test_y3_salt_okuma_google_uclari_gecer(kesim, cmd):
    assert _red(cmd) is False


def test_y3_kesim_guard_google_bing_uclari():
    from scripts.hooks import kesim_guard as kg
    assert kg.index_ucu_mu("https://www.googleapis.com/batch/indexing/v3")
    assert kg.index_ucu_mu(f"{_GSITE}/sitemaps/https%3A%2F%2Fx%2Fs.xml")
    assert not kg.index_ucu_mu(f"{_GSITE}/sitemaps")
    assert not kg.index_ucu_mu("https://searchconsole.googleapis.com/v1/urlInspection/index:inspect")
    assert kg.index_ucu_mu("https://ssl.bing.com/webmaster/api.svc/json/SubmitFeed")
    assert not kg.index_ucu_mu("https://www.bing.com/webmaster/api.svc/json/GetUrlInfo")


# ------------------------------------------------------------ Fable 4. tur: sayfa yolunda /indexnow
UCUNCU = "https://ucuncu-alan.com"


def _red_mcp(tool: str, girdi: dict) -> bool:
    p = {"tool_name": tool, "tool_input": girdi, "session_id": "s-1", "cwd": str(_REPO)}
    return bool(gate._kesim_index_denial(p, gate._gated(p)[1]))


@pytest.mark.parametrize("feedpath", [
    f"https://{MARKA_ALAN}/indexnow/sitemap.xml",
    f"https://{MARKA_ALAN}/indexnow",
    f"{UCUNCU}/indexnow/sitemap.xml",
])
def test_y4_mcp_sitemap_sayfa_yolunda_indexnow_red(kesim, feedpath):
    assert _red_mcp("mcp__gsc__submit_sitemap",
                    {"siteUrl": f"https://{HARIC_ALAN}/", "feedpath": feedpath}) is True


def test_y4_mcp_sitemap_haric_gecer(kesim):
    assert _red_mcp("mcp__gsc__submit_sitemap",
                    {"siteUrl": f"https://{HARIC_ALAN}/",
                     "feedpath": f"https://{HARIC_ALAN}/sitemap.xml"}) is False


@pytest.mark.parametrize("cmd", [
    f"python3 -m {MOD} submit ornek-haric {HU} {UCUNCU}/indexnow/a",
    f"curl -X POST {NOW} -d '{{\"host\":\"{HARIC_ALAN}\",\"key\":\"k\",\"urlList\":[\"{HU}\",\"{UCUNCU}/indexnow/a\"]}}'",
    f"curl -X POST https://search.seznam.cz/indexnow -d '{{\"host\":\"x\",\"key\":\"k\",\"urlList\":[\"{UCUNCU}/indexnow/a\"]}}'",
])
def test_y4_ucuncu_alan_indexnow_yolu_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("cmd", [
    f"curl -X POST {A} -d '{{\"url\":\"https://{HARIC_ALAN}/indexnow/a\",\"type\":\"URL_UPDATED\"}}'",
    f"python3 -m {MOD} submit ornek-haric https://{HARIC_ALAN}/indexnow/a",
    f"curl 'https://searchadvisor.naver.com/indexnow?url={HU}&key=k'",
    f"curl -X POST https://search.seznam.cz/indexnow -d '{{\"host\":\"{HARIC_ALAN}\",\"key\":\"k\",\"urlList\":[\"{HU}\"]}}'",
])
def test_y4_haric_sayfa_indexnow_yolu_ve_uclar_gecer(kesim, cmd):
    assert _red(cmd) is False


def test_y4_hizmet_ucu_yalniz_yol_indexnow_ile_bitiyorsa():
    from scripts.hooks import kesim_guard as kg
    assert not kg.hizmet_ucu_mu(f"{UCUNCU}/indexnow/a")
    assert not kg.hizmet_ucu_mu(f"https://{HARIC_ALAN}/indexnow/sitemap.xml")
    assert kg.hizmet_ucu_mu("https://search.seznam.cz/indexnow", {"search.seznam.cz"})
    assert kg.hizmet_ucu_mu("https://indexnow.yep.com/indexnow/", {"indexnow.yep.com"})
    assert not kg.hizmet_ucu_mu("https://search.seznam.cz/indexnow", {"indexnow.yep.com"})



# ------------------------------------------------------------ Fable 5. tur: yol kolu yalnız istek hostu
_U3 = "https://ucuncu-alan.com"
_UL = "curl -X POST " + NOW + " -d '{{\"host\":\"" + HARIC_ALAN + "\",\"key\":\"k\",\"urlList\":[\"" + HU + "\",\"{u}\"]}}'"


@pytest.mark.parametrize("cmd", [
    *(_UL.format(u=u) for u in (f"{_U3}/indexnow", f"{_U3}/indexnow/", f"{_U3}/blog/indexnow",
                                 f"{_U3}/urun/x/INDEXNOW?utm=1", f"{_U3}/indexnow#x")),
    f"python3 -m {MOD} submit ornek-haric {HU} {_U3}/indexnow",
    f"python3 -m {MOD} submit ornek-haric {HU} {_U3}/kategori/indexnow/",
    f"python3 -m {MOD} submit ornek-haric {HU} https://xn--marka-a.com.tr/indexnow",
    f"curl 'https://www.bing.com/indexnow?url={HU}&url={_U3}/indexnow&key=k'",
])
def test_y5_istek_hostu_olmayan_indexnow_yolu_sayfadir_red(kesim, cmd):
    assert _red(cmd) is True


@pytest.mark.parametrize("arac", ["mcp__gsc__submit_sitemap",
                                  "mcp__plugin_platinum-seo-engine_gsc__submit_sitemap"])
def test_y5_mcp_ucuncu_alan_indexnow_red(kesim, arac):
    assert _red_mcp(arac, {"siteUrl": f"https://{HARIC_ALAN}/", "feedpath": f"{_U3}/indexnow"}) is True


@pytest.mark.parametrize("marka", [
    "https://\uff4darka-a.com.tr/indexnow",       # tam genişlik ｍ
    "https://marka\u00ad-a.com.tr/indexnow",      # yumuşak tire
    "https://marka-a.com\u3002tr/indexnow",       # ideografik nokta
    "https://marka-a\u200b.com.tr/indexnow",      # sıfır genişlik boşluk
    "https://marka-a.com\uff0etr/a",              # tam genişlik nokta
])
def test_y5_marka_unicode_esdeger_yazim_red(kesim, marka):
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU} {marka}") is True
    assert _red(_UL.format(u=marka)) is True


@pytest.mark.parametrize("cmd", [
    f"python3 -m {MOD} submit ornek-haric https://{HARIC_ALAN}/indexnow",
    f"curl -X POST {A} -d '{{\"url\":\"https://{HARIC_ALAN}/indexnow\",\"type\":\"URL_UPDATED\"}}'",
])
def test_y5_haric_yolu_tam_indexnow_tek_sayfa_gecer(kesim, cmd):
    assert _red(cmd) is False


@pytest.mark.parametrize("girdi", [
    {"siteUrl": f"https://{HARIC_ALAN}/", "feedpath": f"https://{HARIC_ALAN}/indexnow"},
    {"siteUrl": f"https://{HARIC_ALAN}/indexnow", "feedpath": f"https://{HARIC_ALAN}/indexnow"},
])
def test_y5_mcp_haric_indexnow_yolu_gecer(kesim, girdi):
    assert _red_mcp("mcp__gsc__submit_sitemap", girdi) is False


def test_y5_yazim_esitleme():
    assert gate._decoded_lower("\uff2darka\u00ad-a\u200b.com\u3002TR\uff61x\uff0ey") == "marka-a.com.tr.x.y"
