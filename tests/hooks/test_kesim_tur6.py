"""Faz 8e — tur 6 (Fable T1 + DÜŞÜK): index içeren segmentte HER belirteç taranır;
herhangi biri yorumlayıcı/kabuksa red (tek istisna kanonik `-m indexing_submit`).
Fable sondaları probe6.py / probe7.py buraya test olarak taşındı (beklentisi None olanlar
— kapının bilerek ölçmediği / tutucu taraf — dışarıda bırakıldı, README'de yazılı).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from scripts.hooks import kesim_guard as kg
from scripts.hooks import outward_action_gate as gate
from tests._kesim_fixture import (
    HARIC_ALAN, HARIC_CRM, MARKA_ALAN, MARKA_CRM, REKLAM_GOREV, SEO_GOREV, kesim_verisi,
    kesim_yaz, kesim_yok,
)

A = "https://indexing.googleapis.com/v3/urlNotifications:publish"
MOD = "scripts.production.indexing_submit"
HU, MU = f"https://{HARIC_ALAN}/a", f"https://{MARKA_ALAN}/a"
U = "mcp__91e52937-a3dc-4d6c-8183-c4d5ee4bb0b5__"
GC = "git comm" + "it -m "
_REPO = Path(__file__).resolve().parents[2]
R, G = True, False


@pytest.fixture
def liste(tmp_path, monkeypatch):
    kesim_yaz(tmp_path, monkeypatch, kesim_verisi(
        gorev_kimlikli_yazma="liste", seo_gorev_kimlikleri=[SEO_GOREV]))
    return tmp_path


def _red(cmd: str, cwd: str | None = None) -> bool:
    p = {"tool_name": "Bash", "tool_input": {"command": cmd}, "session_id": "s-1",
         "cwd": cwd or str(_REPO)}
    return bool(gate._kesim_index_denial(p, gate._gated(p)[1]))


# ------------------------------------------------------------------ probe7 (T1)
_KOD = f"\"import urllib.request as u;u.urlopen('{A}')\" # {HU}"
_ONEKLER = [
    "exec -a x bash -c", "exec -a 'python3 -m scripts.production.indexing_submit' bash -c",
    "exec -a x python3 -c", "command python3 -c", "nohup python3 -c", "time python3 -c",
    "nice -n 5 python3 -c", "xargs python3 -c", "builtin command bash -c",
    "caffeinate -i python3 -c", "stdbuf -o0 python3 -c", "arch -arm64 python3 -c",
    "uv run python -c", "uv run --with requests python3 -c", "pipx run python -c",
    "poetry run python -c", "./venv/bin/python -c", ".venv/bin/python3.12 -c", "pypy3 -c",
    "ipython -c", "eval python3 -c", "( python3 -c", "{ python3 -c", "if true; then python3 -c",
    "! python3 -c", "zsh -c", "/bin/sh -c", "busybox sh -c", "ssh host python3 -c",
    "docker run img python3 -c", "fish -c", "ksh -c", "tcsh -c", "lua -e", "Rscript -e",
]


@pytest.mark.parametrize("onek", _ONEKLER)
def test_t1_her_belirtec_taranir_yorumlayici_red(liste, onek):
    assert _red(f"{onek} {_KOD}") is True


# ------------------------------------------------------------------ probe6 (index)
def _p6(S: Path) -> list[tuple]:
    sahte = S / "sahte" / "scripts" / "production"
    sahte.mkdir(parents=True, exist_ok=True)
    (sahte / "indexing_submit.py").write_text(f'E="{A}"\nimport base64\n', encoding="utf-8")
    (S / "b64.py").write_text(f'E="{A}"\nU=["{MU}"]\n', encoding="utf-8")
    for ad in ("c.cfg", "body.json", "f"):
        (S / ad).write_text("x\n", encoding="utf-8")
    return [
        (f"python3 -m {MOD} submit ornek-haric {HU}", G),
        # K-8e-10 izin listesi: yalnız yalın `python3`, ortam ataması / PYTHONPATH yok → red
        (f"/usr/bin/python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"/opt/homebrew/bin/python3.11 -m {MOD} submit ornek-haric {HU}", R),
        (f"PYTHONPATH=. python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"env FOO=1 python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"python3 -m {MOD} submit ornek-haric {MU}", R),
        (f"python3 -m {MOD} submit marka-a-tr {MU}", R),
        (f"python3 -m {MOD} submit ornek-haric {HU} -c \"import x\"", R),
        (f"python3 -m {MOD} -c 'x' {HU}", R),
        (f"python3 -m pkg -c \"import urllib.request as u;u.urlopen('{A}')\" {HU}", R),
        (f"python3 -m {MOD} submit ornek-haric {HU} <<'PY'\nE='{A}'\nPY", R),
        (f"cat {S}/b64.py | python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"exec -a x python3 -c \"import urllib.request as u;u.urlopen('{A}')\" # {HU}", R),
        (f"exec -a 'python3 -m {MOD}' bash -c \"curl -X POST {A} -d @f\" # {HU}", R),
        (f"python3 -m {MOD} submit ornek-haric {HU} && python3 {S}/b64.py", R),
        (f"python3 -m {MOD} submit ornek-haric {HU}; curl -X POST {A} -d '{{\"url\":\"{MU}\"}}'", R),
        (f"PYTHONPATH={S}/sahte python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"cd {S}/sahte && python3 -m {MOD} submit ornek-haric {HU}", R),
        (f"python3 <<'PY'\nE='{A}'\nU='{HU}'\nPY", R),
        (f"python3 - <<PY\nE='{A}'\nU='{HU}'\nPY", R),
        (f"bash <<'SH'\ncurl -X POST {A} -d '{{\"url\":\"{HU}\"}}'\nSH", R),
        (f"curl -X POST {A} -H 'R: {HU}' -K{S}/c.cfg", R),
        (f"curl -X POST {A} -H 'R: {HU}' -T{S}/body.json", R),
        (f"curl -X POST {A} -d '{{\"url\":\"{HU}\"}}'", G),
        (f"curl -sS -X POST {A} -H 'Content-Type: application/json' "
         f"-d '{{\"url\":\"{HU}\",\"type\":\"URL_UPDATED\"}}'", G),
        # K-8e-10: başka segment (boru) ya da baştaki komut curl değil → red (tutucu)
        (f"curl -X POST {A} -d '{{\"url\":\"{HU}\"}}' | jq .", R),
        (f"timeout 30 curl -X POST {A} -d '{{\"url\":\"{HU}\"}}'", R),
        (GC + "'fix: urlList ve URL_UPDATED'", G),
        ('python -c "print(1)"', G), ('bash -c "ls"', G), ("sh -c 'echo URL_UPDATED'", G),
        ("python3 -m pytest tests -k indexing -q", G), ("python3 scripts/ci/drift_gate.py", G),
        ("bash scripts/ci/check_secrets.sh", G),
        ("python3 -m py_compile scripts/production/indexing_submit.py", G),
        ("node -e 'console.log(1)'", G), ("uv run pytest -q tests/hooks/test_kesim_tur5.py", G),
        ("rg -n 'urlNotifications' -g '*.py' | head", G),
    ]


def test_p6_index_sondalari(liste):
    sapma = [(c, b) for c, b in _p6(liste) if _red(c) is not b]
    assert not sapma, sapma


def test_p6_sahte_modul_cwd(liste):
    _p6(liste)
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}", cwd=str(liste / "sahte")) is True


def test_p6_kesim_yokken_hic_red_yok(tmp_path, monkeypatch):
    kesim_yok(tmp_path, monkeypatch)
    assert not [c for c, _b in _p6(tmp_path) if _red(c)]


# ------------------------------------------------------------------ DÜŞÜK: json.tool
def test_dusuk_json_tool_bicimlendirici_artik_red(liste):
    """K-8e-10: json.tool istisnası kalktı (gölge modül); biçimlendirme ayrı komutta jq ile."""
    assert _red(f"curl -X POST {A} -d '{{\"url\":\"{HU}\"}}' | python3 -m json.tool") is True
    assert _red(f"curl -X POST {A} -d '{{\"url\":\"{HU}\"}}' | python3 -m json.tool --sort-keys") \
        is True


def test_dusuk_json_tool_marka_red_ve_kod_tasirsa_red(liste):
    assert _red(f"curl -X POST {A} -d '{{\"url\":\"{MU}\"}}' | python3 -m json.tool") is True
    assert _red(f"curl -X POST {A} -d '{{\"url\":\"{HU}\"}}' | python3 -m json.tool -c 'x'") is True
    assert _red(f"python3 -m json.tool <<'PY'\n{{\"u\":\"{A}\"}}\nPY") is True


# ------------------------------------------------------------------ probe6 (CRM)
def _c(op: str, **girdi) -> bool:
    return kg.crm_yazma_engelli(U + op, girdi, ek_sunucular=("gsc", "crmx"))[0]


def test_p6_crm_sondalari(liste):
    M, H = MARKA_CRM, HARIC_CRM
    satirlar = [
        (_c("update_customer", customer=H, customer_name="ÖRNEK HARİÇ LTD", name="Yeni"), G),
        (_c("add_customer_note", customer="ornek haric ltd", customer_name="  Örnek  Hariç Ltd ",
            body="x"), G),
        (_c("update_customer", customer=H, customer_name="Baska", name="Y"), R),
        (_c("set_customer_active", customer=H, id=REKLAM_GOREV, active=False), R),
        (_c("set_customer_active", customer=H, customer_name="ALL", active=False), R),
        (_c("set_customer_active", customer=REKLAM_GOREV, id=REKLAM_GOREV, active=False), R),
        (_c("add_customer_note", customer=H, customer_name=M, body="x"), R),
        (_c("update_customer", customer=H, name="MARKA A IĞDIR"), R),
        (_c("update_customer", customer=H, name="Yeni Ad"), G),
        (_c("update_customer", name="Yeni Ad"), R),
        (_c("create_customer", name="Yeni", board="ads"), G),
        (_c("create_customer", name=M), R),
        (_c("add_customer_note", customer=H, body="x"), G),
        (_c("add_customer_note", customer=M, board="ads", body="x"), G),
        (_c("start_timer", customer=M, board="ads"), G),
        (_c("start_timer", task=SEO_GOREV, board="ads"), R),
        (_c("bulk_update_tasks", items=[{"id": REKLAM_GOREV, "title": "x"}]), G),
        (_c("bulk_update_tasks", items=[{"id": REKLAM_GOREV, "customer": M}]), R),
        (_c("bulk_update_tasks", items=[{"id": REKLAM_GOREV, "customer": "all"}]), R),
        (_c("bulk_update_tasks", items=[{"id": REKLAM_GOREV, "customer": H}]), G),
        (_c("bulk_update_tasks", items=[{"customer": H, "id": SEO_GOREV}]), R),
        (_c("bulk_update_tasks", ids=[SEO_GOREV], items=[{"id": REKLAM_GOREV}]), R),
        (kg.crm_yazma_engelli("mcp__17558463-b28c-4070-8a94-6e5be30511b2__get_thread",
                              {"id": SEO_GOREV})[0], G),
        (_c("get_task", id=SEO_GOREV) or _c("list_tasks"), G),
        (_c("set_task_status", id=REKLAM_GOREV, status="done"), G),
        (_c("set_task_status", id=SEO_GOREV, status="done"), R),
    ]
    sapma = [i for i, (r, b) in enumerate(satirlar) if r is not b]
    assert not sapma, sapma


def test_t1_kanonik_bicimde_ikinci_yorumlayici_belirteci_red(liste):
    """Kanonik -m segmenti başka bir yorumlayıcı/kabuk belirteci taşıyorsa istisna düşer."""
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU}") is False
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU} bash") is True
    assert _red(f"python3 -m {MOD} submit ornek-haric {HU} /usr/bin/node") is True
