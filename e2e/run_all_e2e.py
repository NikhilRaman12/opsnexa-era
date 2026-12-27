"""Cross-platform End-to-End Test Runner for OpsNexa Era.

Executes:
  1. Backend E2E suite (pytest on isolated temp SQLite DB with business payloads)
  2. Frontend production build check (tsc -b && vite build)
  3. Frontend real-browser E2E suite (Playwright against isolated uvicorn + vite preview)
"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
E2E_BACKEND_DIR = REPO_ROOT / "e2e" / "backend"
E2E_FRONTEND_DIR = REPO_ROOT / "e2e" / "frontend"


def _find_python() -> str:
    win = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    nix = BACKEND_DIR / ".venv" / "bin" / "python"
    if win.exists():
        return str(win)
    if nix.exists():
        return str(nix)
    return sys.executable


def _find_npm() -> str:
    return shutil.which("npm.cmd") or shutil.which("npm") or "npm"


def _wait_http(url: str, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status < 500:
                    return
        except Exception:
            time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {url}")


def run_step(title: str, cmd: list[str], cwd: Path, env: dict | None = None) -> None:
    print(f"\n=== {title} ===")
    res = subprocess.run(cmd, cwd=str(cwd), env=env)
    if res.returncode != 0:
        raise SystemExit(res.returncode)


def main() -> None:
    py = _find_python()
    npm = _find_npm()

    # 1. Backend E2E suite (isolated temp DB managed inside conftest.py)
    run_step(
        "1/3 Backend E2E Suite (pytest + business payloads)",
        [py, "-m", "pytest", str(E2E_BACKEND_DIR), "-v"],
        cwd=BACKEND_DIR,
    )

    # 2. Frontend TypeScript + Vite build verification
    run_step(
        "2/3 Frontend Typecheck & Production Build",
        [npm, "run", "build"],
        cwd=FRONTEND_DIR,
    )

    # 3. Real-browser Frontend E2E against isolated backend + Vite dev server
    print("\n=== 3/3 Frontend Real-Browser E2E (Playwright) ===")
    tmp_db = Path(tempfile.gettempdir()) / f"opsnexa_e2e_browser_{os.getpid()}.db"
    if tmp_db.exists():
        tmp_db.unlink()

    api_env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{tmp_db.as_posix()}",
        "ENABLE_LIVE_GEMINI": "false",
        "IRYS_ENABLE_EXTERNAL_UPLOAD": "false",
        "ENVIRONMENT": "development",
    }
    api_log_path = Path(tempfile.gettempdir()) / f"opsnexa_e2e_api_{os.getpid()}.log"
    fe_log_path = Path(tempfile.gettempdir()) / f"opsnexa_e2e_fe_{os.getpid()}.log"
    api_log = open(api_log_path, "w", encoding="utf-8")
    fe_log = open(fe_log_path, "w", encoding="utf-8")
    api_proc = subprocess.Popen(
        [py, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(BACKEND_DIR),
        env=api_env,
        stdout=api_log,
        stderr=subprocess.STDOUT,
    )
    fe_proc = subprocess.Popen(
        [npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", "4173", "--strictPort"],
        cwd=str(FRONTEND_DIR),
        stdout=fe_log,
        stderr=subprocess.STDOUT,
    )

    try:
        _wait_http("http://127.0.0.1:8000/api/v1/health", 30)
        _wait_http("http://127.0.0.1:4173/", 30)
        e2e_env = {**os.environ, "E2E_FRONTEND_URL": "http://127.0.0.1:4173"}
        res = subprocess.run(["node", "test_frontend_e2e.mjs"], cwd=str(E2E_FRONTEND_DIR), env=e2e_env)
        if res.returncode != 0:
            raise SystemExit(res.returncode)
    finally:
        for proc in (fe_proc, api_proc):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
        for f in (fe_log, api_log):
            try:
                f.close()
            except OSError:
                pass
        for p in (api_log_path, fe_log_path):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        for suffix in ("", "-shm", "-wal"):
            p = Path(f"{tmp_db}{suffix}")
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

    print("\nALL E2E SUITES PASSED SUCCESSFULLY.")


if __name__ == "__main__":
    main()

