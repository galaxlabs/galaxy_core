from __future__ import annotations

import os
import subprocess
import sys
import json
import shutil
import socket
import signal
from pathlib import Path

import click
from rich.console import Console


console = Console()
ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
FRONTEND_DIR = ROOT / "frontend"


def _python_bin() -> str:
    return sys.executable


def _run(cmd: list[str], cwd: Path | None = None) -> int:
    console.print(f"[cyan]$ {' '.join(cmd)}[/cyan]")
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT))
    return proc.returncode


def _ensure_frappe_like_layout() -> None:
    # Keep conventions familiar for Frappe users.
    for rel in (
        "apps",
        "sites",
        "sites/assets",
        "sites/logs",
        "config",
        ".data",
        ".data/logs",
    ):
        (ROOT / rel).mkdir(parents=True, exist_ok=True)

    common_cfg = ROOT / "sites" / "common_site_config.json"
    if not common_cfg.exists():
        common_cfg.write_text(
            json.dumps(
                {
                    "db_engine": os.getenv("GALAXY_DB_ENGINE", "sqlite"),
                    "default_site": "site1.local",
                    "developer_mode": 1,
                },
                indent=2,
            )
            + "\n"
        )

    apps_txt = ROOT / "sites" / "apps.txt"
    if not apps_txt.exists():
        apps_txt.write_text("core\n")


def _npm_install() -> int:
    if not FRONTEND_DIR.exists() or not (FRONTEND_DIR / "package.json").exists():
        console.print("[yellow]frontend package.json not found, skipping npm install[/yellow]")
        return 0
    if not shutil.which("npm"):
        console.print("[yellow]npm binary not found, skipping frontend install[/yellow]")
        return 0
    return _run(["npm", "install"], cwd=FRONTEND_DIR)


def _port_available(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def _find_available_port(host: str, start_port: int, max_attempts: int = 100) -> int:
    for port in range(start_port, start_port + max_attempts):
        if _port_available(host, port):
            return port
    raise click.ClickException(
        f"No free port found on {host} in range {start_port}-{start_port + max_attempts - 1}"
    )


def _resolve_port(host: str, raw_port: str, default_auto_start: int) -> int:
    normalized = (raw_port or "").strip().lower()
    if normalized == "auto":
        return _find_available_port(host, default_auto_start)
    try:
        requested = int(normalized)
    except ValueError as err:
        raise click.ClickException("Port must be an integer or `auto`") from err
    if requested <= 0 or requested > 65535:
        raise click.ClickException("Port must be in range 1-65535")
    if _port_available(host, requested):
        return requested
    fallback = _find_available_port(host, requested + 1)
    console.print(f"[yellow]Port {requested} is busy, switching to {fallback}[/yellow]")
    return fallback


@click.group()
def main() -> None:
    """Galaxy Core CLI (bench-like bootstrap)."""


@main.command()
def check() -> None:
    """Validate project layout and Python path."""
    required = [
        ROOT / "pyproject.toml",
        WEB_DIR / "manage.py",
        WEB_DIR / "config" / "settings.py",
        ROOT / "apps" / "core" / "apps.py",
    ]
    missing = [p for p in required if not p.exists()]
    if missing:
        for p in missing:
            console.print(f"[red]missing:[/red] {p}")
        raise SystemExit(1)
    console.print("[green]Project structure OK[/green]")
    console.print(f"Python: {_python_bin()}")
    console.print(f"Root: {ROOT}")


@main.command("init")
def init_cmd() -> None:
    """Initialize local runtime directories."""
    _ensure_frappe_like_layout()
    (ROOT / "web" / "templates").mkdir(parents=True, exist_ok=True)
    console.print(f"[green]Initialized[/green] {ROOT}")


@main.command("setup")
@click.option("--with-migrate/--no-migrate", default=True, show_default=True)
@click.option("--with-frontend/--no-frontend", default=True, show_default=True)
def setup_cmd(with_migrate: bool, with_frontend: bool) -> None:
    """One-shot setup for new users (similar to bench bootstrap)."""
    _ensure_frappe_like_layout()
    (ROOT / "web" / "templates").mkdir(parents=True, exist_ok=True)
    if with_frontend:
        rc = _npm_install()
        if rc != 0:
            raise SystemExit(rc)
    if with_migrate:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        rc = _run([_python_bin(), "manage.py", "migrate"], cwd=WEB_DIR)
        if rc != 0:
            raise SystemExit(rc)
    console.print("[green]Setup complete[/green]")


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default="8000", show_default=True, type=str)
def start(host: str, port: str) -> None:
    """Run development server."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    target_port = _resolve_port(host, port, 8000)
    rc = _run([_python_bin(), "manage.py", "runserver", f"{host}:{target_port}"], cwd=WEB_DIR)
    raise SystemExit(rc)


@main.command("migrate")
def migrate_cmd() -> None:
    """Run Django migrations."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    rc = _run([_python_bin(), "manage.py", "migrate"], cwd=WEB_DIR)
    raise SystemExit(rc)


@main.command("dev")
@click.option("--host", default="127.0.0.1", show_default=True)
@click.option("--port", default="auto", show_default=True, type=str, help="Django port")
@click.option(
    "--frontend-port",
    default="auto",
    show_default=True,
    type=str,
    help="Vite port",
)
@click.option("--with-frontend/--no-frontend", default=True, show_default=True)
def dev_cmd(host: str, port: str, frontend_port: str, with_frontend: bool) -> None:
    """Run backend + frontend dev servers together."""
    backend_port = _resolve_port(host, port, 8000)
    frontend_host = "127.0.0.1"
    resolved_frontend_port = _resolve_port(frontend_host, frontend_port, 5173)

    env = os.environ.copy()
    env.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    env["VITE_DEV_API_PROXY_TARGET"] = f"http://{host}:{backend_port}"

    backend_cmd = [_python_bin(), "manage.py", "runserver", f"{host}:{backend_port}"]
    frontend_cmd = ["npm", "run", "dev", "--", "--host", host, "--port", str(resolved_frontend_port)]

    console.print(f"[cyan]$ {' '.join(backend_cmd)}[/cyan]")
    backend = subprocess.Popen(backend_cmd, cwd=str(WEB_DIR), env=env)
    frontend = None

    try:
        if with_frontend:
            if not shutil.which("npm"):
                raise click.ClickException("npm not found; run with --no-frontend or install npm")
            if not (FRONTEND_DIR / "package.json").exists():
                raise click.ClickException("frontend/package.json not found")
            console.print(f"[cyan]$ {' '.join(frontend_cmd)}[/cyan]")
            frontend = subprocess.Popen(frontend_cmd, cwd=str(FRONTEND_DIR), env=env)

        console.print(
            f"[green]Backend:[/green] http://{host}:{backend_port}  "
            f"[green]API:[/green] http://{host}:{backend_port}/api/health"
        )
        if with_frontend:
            console.print(f"[green]Frontend:[/green] http://{host}:{resolved_frontend_port}")

        backend_rc = backend.wait()
        if backend_rc != 0:
            raise SystemExit(backend_rc)
        if frontend:
            frontend.wait()
    except KeyboardInterrupt:
        console.print("[yellow]Stopping dev servers...[/yellow]")
    finally:
        for proc in (frontend, backend):
            if not proc:
                continue
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
        for proc in (frontend, backend):
            if not proc:
                continue
            if proc.poll() is None:
                proc.terminate()


if __name__ == "__main__":
    main()
