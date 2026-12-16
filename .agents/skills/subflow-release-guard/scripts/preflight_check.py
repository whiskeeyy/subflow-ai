"""
SubFlow AI - Release Pre-flight Readiness Check
Read-only verification script covering secret hygiene, dependency imports,
dead-code/fake-feature detection, version consistency, and desktop hardening warnings.
"""
import importlib
import os
import re
import sys
import tempfile
from pathlib import Path

if sys.platform == "win32":
    try:
        if sys.stdout is not None:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr is not None:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[4]

REQUIREMENT_IMPORT_MAP = {
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "websockets": "websockets",
    "python-dotenv": "dotenv",
    "python-multipart": "multipart",
    "requests": "requests",
    "openai": "openai",
    "deep-translator": "deep_translator",
    "faster-whisper": "faster_whisper",
    "huggingface-hub": "huggingface_hub",
    "pydantic": "pydantic",
    "urllib3": "urllib3",
    "pywebview": "webview",
}

FORBIDDEN_PATTERNS = [
    "tts_task",
    "download_task",
    "settingAutoCleanupSource",
    "auto_cleanup_source_video",
]

SCAN_DIRS = ["backend", "frontend"]
SCAN_FILES = ["requirements.txt", "SubFlowAI.spec"]


def parse_requirement_name(line: str) -> str:
    clean = line.strip()
    if not clean or clean.startswith("#"):
        return ""
    pkg = re.split(r"[><=!~;\[]", clean, maxsplit=1)[0].strip().lower()
    return pkg


def main() -> int:
    fails = 0
    warns = 0

    def record_pass(msg: str):
        print(f"[PASS] {msg}")

    def record_warn(msg: str):
        nonlocal warns
        warns += 1
        print(f"[WARN] {msg}")

    def record_fail(msg: str):
        nonlocal fails
        fails += 1
        print(f"[FAIL] {msg}")

    print(f"=== SubFlow AI Pre-flight Check ({ROOT}) ===")

    # 1. PyInstaller spec secret & hiddenimport hygiene
    spec_path = ROOT / "SubFlowAI.spec"
    if not spec_path.exists():
        record_fail("Missing SubFlowAI.spec")
    else:
        spec_text = spec_path.read_text(encoding="utf-8", errors="replace")
        if re.search(r"['\"]\.env['\"]", spec_text):
            record_fail("SubFlowAI.spec references '.env' — secrets must NEVER be bundled.")
        else:
            record_pass("SubFlowAI.spec does not bundle .env")

        if "engineio.async_drivers.asgi" in spec_text:
            record_fail("SubFlowAI.spec still contains unused hiddenimport 'engineio.async_drivers.asgi'")
        else:
            record_pass("SubFlowAI.spec hiddenimports clean")

    # 2. Check all requirements.txt imports + backend.app import with isolated APPDATA
    req_path = ROOT / "requirements.txt"
    if not req_path.exists():
        record_fail("Missing requirements.txt")
    else:
        missing_pkgs = []
        for raw_line in req_path.read_text(encoding="utf-8", errors="replace").splitlines():
            pkg = parse_requirement_name(raw_line)
            if not pkg:
                continue
            mod_name = REQUIREMENT_IMPORT_MAP.get(pkg, pkg.replace("-", "_"))
            try:
                importlib.import_module(mod_name)
            except Exception as exc:
                missing_pkgs.append(f"{pkg} ({exc})")
        if missing_pkgs:
            record_fail(f"Unimportable requirements: {', '.join(missing_pkgs)}")
        else:
            record_pass("All packages in requirements.txt are importable")

    sys.path.insert(0, str(ROOT))
    old_appdata = os.environ.get("APPDATA")
    try:
        with tempfile.TemporaryDirectory(prefix="subflow_preflight_") as tmp_appdata:
            os.environ["APPDATA"] = tmp_appdata
            app_mod = importlib.import_module("backend.app")
            app_ver = getattr(app_mod.app, "version", "unknown")
            record_pass(f"backend.app imported cleanly (FastAPI version={app_ver})")
    except Exception as exc:
        record_fail(f"Failed importing backend.app: {exc}")
        app_ver = "unknown"
    finally:
        if old_appdata is not None:
            os.environ["APPDATA"] = old_appdata

    # 3. Dead-code / fake-feature scan
    hits = []
    files_to_scan = [ROOT / f for f in SCAN_FILES if (ROOT / f).exists()]
    for d in SCAN_DIRS:
        dir_path = ROOT / d
        if dir_path.exists():
            for p in dir_path.rglob("*"):
                if p.is_file() and p.suffix.lower() in {".py", ".html", ".js", ".css"}:
                    files_to_scan.append(p)

    for p in files_to_scan:
        content = p.read_text(encoding="utf-8", errors="replace")
        for pat in FORBIDDEN_PATTERNS:
            if pat in content:
                hits.append(f"{p.relative_to(ROOT)} -> '{pat}'")

    if hits:
        record_fail("Found removed/fake feature references: " + "; ".join(hits))
    else:
        record_pass("Zero dead-code or removed fake-feature references in backend/frontend/spec")

    # 4. Version consistency check
    iss_ver = None
    iss_path = ROOT / "installer.iss"
    if iss_path.exists():
        m = re.search(r'#define\s+MyAppVersion\s+"([^"]+)"', iss_path.read_text(encoding="utf-8", errors="replace"))
        if m:
            iss_ver = m.group(1)

    html_path = ROOT / "frontend" / "index.html"
    html_text = html_path.read_text(encoding="utf-8", errors="replace") if html_path.exists() else ""
    readme_path = ROOT / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8", errors="replace") if readme_path.exists() else ""

    if iss_ver and app_ver.startswith(iss_ver) and f"v{iss_ver}" in html_text and iss_ver in readme_text:
        record_pass(f"Version strings aligned across backend/installer/UI/README ({iss_ver} / {app_ver})")
    else:
        record_warn(f"Version mismatch detected: backend={app_ver}, installer={iss_ver}")

    # 5. Desktop hardening warnings (v2.1.1 backlog awareness)
    sm_path = ROOT / "backend" / "settings_manager.py"
    if sm_path.exists():
        sm_text = sm_path.read_text(encoding="utf-8", errors="replace")
        if 'DEFAULT_OUTPUTS_DIR = str(PROJECT_ROOT / "outputs")' in sm_text:
            record_warn("DEFAULT_OUTPUTS_DIR still points inside PROJECT_ROOT/outputs (Program Files permission risk in installer builds)")
        else:
            record_pass("DEFAULT_OUTPUTS_DIR is decoupled from installation directory")

    if "https://cdn.tailwindcss.com" in html_text:
        record_warn("frontend/index.html loads Tailwind from online CDN (layout breaks when desktop machine is offline)")
    else:
        record_pass("frontend/index.html uses offline-capable CSS")

    print(f"=== Summary: {fails} FAIL, {warns} WARN ===")
    return 1 if fails > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
