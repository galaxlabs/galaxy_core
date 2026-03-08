from pathlib import Path
import json
import re
import subprocess
import sys
import textwrap

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.shortcuts import render
from django.views.decorators.http import require_http_methods
from .models import PlatformSetting


def core_ping(_request):
    return JsonResponse({"ok": True, "module": "core"})


def core_version(_request):
    return JsonResponse({"version": "0.1.0", "name": "galaxy-core"})


ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT / "web"
SITES_DIR = ROOT / "sites"
SCRIPTS_DIR = ROOT / "scripts" / "generated"


def _load_common_site_config() -> dict:
    cfg_path = SITES_DIR / "common_site_config.json"
    if not cfg_path.exists():
        return {}
    try:
        return json.loads(cfg_path.read_text())
    except json.JSONDecodeError:
        return {}


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n")


def _slugify_site_name(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9._-]+", "-", (value or "").strip().lower())
    text = text.strip(".-")
    return text


def _is_valid_host_name(value: str) -> bool:
    host = (value or "").strip().lower()
    if not host or " " in host or "/" in host:
        return False
    return bool(re.fullmatch(r"[a-z0-9.-]+", host))


def _nginx_server_block(host_name: str, backend_host: str, backend_port: str) -> str:
    host = host_name.strip()
    proxy = f"{backend_host.strip() or '127.0.0.1'}:{backend_port.strip() or '8000'}"
    return textwrap.dedent(
        f"""
        server {{
            listen 80;
            server_name {host};

            client_max_body_size 50m;

            location / {{
                proxy_pass http://{proxy};
                proxy_set_header Host $host;
                proxy_set_header X-Real-IP $remote_addr;
                proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
                proxy_set_header X-Forwarded-Proto $scheme;
            }}
        }}
        """
    ).strip() + "\n"


def _write_domain_setup_script(host_name: str, ssl_email: str, enable_ssl: bool) -> Path:
    script_path = SCRIPTS_DIR / f"setup_{host_name.replace('.', '_')}.sh"
    nginx_src = ROOT / "config" / "nginx" / "sites-available" / f"{host_name}.conf"
    ssl_flag = "1" if enable_ssl else "0"
    email = ssl_email.strip()
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(
        textwrap.dedent(
            f"""\
            #!/usr/bin/env bash
            set -euo pipefail

            HOST="{host_name}"
            NGINX_SRC="{nginx_src}"
            WITH_SSL="{ssl_flag}"
            SSL_EMAIL="{email}"

            run_priv() {{
              if [[ $EUID -eq 0 ]]; then
                "$@"
              elif sudo -n true 2>/dev/null; then
                sudo "$@"
              else
                echo "Need sudo privileges for: $*"
                echo "Run this script manually with sudo:"
                echo "  sudo {script_path}"
                exit 1
              fi
            }}

            if [[ ! -f "$NGINX_SRC" ]]; then
              echo "Nginx source config not found: $NGINX_SRC"
              exit 1
            fi

            run_priv mkdir -p /etc/nginx/sites-enabled
            if grep -q "include /etc/nginx/sites-enabled/\\*;" /etc/nginx/nginx.conf 2>/dev/null; then
              TARGET_DIR="/etc/nginx/sites-enabled"
              run_priv mkdir -p "$TARGET_DIR"
            else
              TARGET_DIR="/etc/nginx/conf.d"
              run_priv mkdir -p "$TARGET_DIR"
            fi

            run_priv ln -sf "$NGINX_SRC" "$TARGET_DIR/${{HOST}}.conf"
            run_priv nginx -t
            run_priv systemctl reload nginx
            echo "Nginx enabled for $HOST via $TARGET_DIR/${HOST}.conf"

            if [[ "$WITH_SSL" == "1" ]]; then
              if ! command -v certbot >/dev/null 2>&1; then
                echo "certbot not found; install certbot and run:"
                echo "  sudo certbot --nginx -d $HOST -m $SSL_EMAIL --agree-tos --no-eff-email --redirect -n"
                exit 2
              fi
              if [[ -z "$SSL_EMAIL" ]]; then
                echo "SSL email missing. Re-run installer with SSL Email."
                exit 1
              fi
              run_priv certbot --nginx -d "$HOST" -m "$SSL_EMAIL" --agree-tos --no-eff-email --redirect -n
              echo "SSL enabled for $HOST"
            fi
            """
        )
    )
    script_path.chmod(0o750)
    return script_path


def _run_migrate() -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "manage.py", "migrate"],
        cwd=str(WEB_DIR),
        capture_output=True,
        text=True,
    )
    output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    return proc.returncode, output.strip()


def _installed_sites() -> list[dict]:
    common = _load_common_site_config()
    domains = common.get("domains") or {}
    sites = common.get("sites") or []
    result = []
    for site_name in sites:
        host = ""
        for domain, mapped in domains.items():
            if mapped == site_name:
                host = domain
                break
        result.append({"site_name": site_name, "host_name": host})
    return result


@require_http_methods(["GET", "POST", "HEAD"])
def installer(request):
    message = ""
    details: list[str] = []
    error = ""
    if request.method == "POST":
        payload = {
            "GALAXY_DB_ENGINE": request.POST.get("db_engine", "sqlite").strip() or "sqlite",
            "GALAXY_DB_NAME": request.POST.get("db_name", "galaxy_core").strip() or "galaxy_core",
            "GALAXY_DB_USER": request.POST.get("db_user", "").strip(),
            "GALAXY_DB_PASSWORD": request.POST.get("db_password", "").strip(),
            "GALAXY_DB_HOST": request.POST.get("db_host", "127.0.0.1").strip() or "127.0.0.1",
            "GALAXY_DB_PORT": request.POST.get("db_port", "").strip(),
            "GALAXY_DEBUG": "1",
        }
        site_name = _slugify_site_name(request.POST.get("site_name", "site1.local"))
        host_name = (request.POST.get("host_name", "").strip() or site_name).lower()
        set_default = request.POST.get("set_default") == "on"
        run_migrate_now = request.POST.get("run_migrate") == "on"
        generate_nginx = request.POST.get("generate_nginx") == "on"
        enable_ssl = request.POST.get("enable_ssl") == "on"
        apply_domain_now = request.POST.get("apply_domain_now") == "on"
        ssl_email = request.POST.get("ssl_email", "").strip()
        backend_port = (request.POST.get("backend_port", "8000").strip() or "8000")

        if not site_name:
            error = "Site Name is required."
        elif not host_name:
            error = "Host Name is required."
        elif not _is_valid_host_name(host_name):
            error = "Host Name is invalid. Use letters, numbers, dots and hyphens."
        elif enable_ssl and not ssl_email:
            error = "SSL Email is required when Enable SSL is checked."
        else:
            env_lines = [f"{k}={json.dumps(v) if ' ' in str(v) else v}" for k, v in payload.items()]
            (ROOT / ".env").write_text("\n".join(env_lines) + "\n")
            details.append("Saved .env database/runtime configuration.")

            common = _load_common_site_config()
            common["db_engine"] = payload["GALAXY_DB_ENGINE"]
            common["developer_mode"] = 1
            common.setdefault("sites", [])
            common.setdefault("domains", {})
            if site_name not in common["sites"]:
                common["sites"].append(site_name)
            common["domains"][host_name] = site_name
            if set_default or not common.get("default_site"):
                common["default_site"] = site_name
            _save_json(SITES_DIR / "common_site_config.json", common)
            details.append(f"Linked domain `{host_name}` -> site `{site_name}`.")

            site_cfg = {
                "site_name": site_name,
                "host_name": host_name,
                "db_name": payload["GALAXY_DB_NAME"],
                "db_engine": payload["GALAXY_DB_ENGINE"],
                "db_host": payload["GALAXY_DB_HOST"],
                "db_port": payload["GALAXY_DB_PORT"],
            }
            _save_json(SITES_DIR / site_name / "site_config.json", site_cfg)
            details.append(f"Wrote site config: sites/{site_name}/site_config.json")

            if generate_nginx:
                nginx_dir = ROOT / "config" / "nginx" / "sites-available"
                nginx_file = nginx_dir / f"{host_name}.conf"
                nginx_file.parent.mkdir(parents=True, exist_ok=True)
                nginx_file.write_text(
                    _nginx_server_block(host_name, "127.0.0.1", backend_port)
                )
                details.append(f"Generated nginx config: {nginx_file}")
                script_path = _write_domain_setup_script(host_name, ssl_email, enable_ssl)
                details.append(f"Generated setup helper: {script_path}")
                details.append(f"Run manually: sudo {script_path}")
                if apply_domain_now:
                    proc = subprocess.run([str(script_path)], capture_output=True, text=True)
                    script_output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                    if proc.returncode == 0:
                        details.append("Domain apply succeeded (nginx and SSL if selected).")
                    else:
                        details.append("Domain apply failed (likely sudo/certbot requirement).")
                        if script_output:
                            details.append(script_output)

            if run_migrate_now:
                rc, out = _run_migrate()
                if rc == 0:
                    details.append("Database migrations completed successfully.")
                else:
                    details.append("Migration failed. Check output below.")
                    details.append(out or "No migration output captured.")

            message = "Installer onboarding saved successfully."

    context = {
        "message": message,
        "error": error,
        "details": details,
        "installed_sites": _installed_sites(),
    }
    return render(request, "installer.html", context)


def _serialize_setting(setting: PlatformSetting) -> dict:
    return {
        "id": setting.id,
        "key": setting.key,
        "value": setting.value,
        "modified_at": setting.modified_at.isoformat(),
    }


def _json_error(message: str, status: int = 400) -> JsonResponse:
    return JsonResponse({"ok": False, "error": message}, status=status)


def _json_body(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return None


@csrf_exempt
@require_http_methods(["GET", "POST"])
def platform_settings(request):
    if request.method == "GET":
        query = (request.GET.get("q") or "").strip()
        qs = PlatformSetting.objects.all().order_by("key")
        if query:
            qs = qs.filter(key__icontains=query)
        results = [_serialize_setting(row) for row in qs]
        return JsonResponse({"ok": True, "count": len(results), "results": results})

    payload = _json_body(request)
    if payload is None:
        return _json_error("Invalid JSON body")

    key = str(payload.get("key", "")).strip()
    if not key:
        return _json_error("Field `key` is required")

    value = payload.get("value", {})
    if value is None:
        value = {}
    if not isinstance(value, (dict, list, str, int, float, bool)):
        return _json_error("Field `value` must be JSON-serializable")

    if PlatformSetting.objects.filter(key=key).exists():
        return _json_error(f"Setting key `{key}` already exists", status=409)

    row = PlatformSetting.objects.create(key=key, value=value)
    return JsonResponse({"ok": True, "doc": _serialize_setting(row)}, status=201)


@csrf_exempt
@require_http_methods(["GET", "PUT", "PATCH", "DELETE"])
def platform_setting_detail(request, setting_id: int):
    row = PlatformSetting.objects.filter(id=setting_id).first()
    if not row:
        return _json_error("Setting not found", status=404)

    if request.method == "GET":
        return JsonResponse({"ok": True, "doc": _serialize_setting(row)})

    if request.method == "DELETE":
        row.delete()
        return JsonResponse({"ok": True})

    payload = _json_body(request)
    if payload is None:
        return _json_error("Invalid JSON body")

    new_key = payload.get("key")
    if new_key is not None:
        normalized_key = str(new_key).strip()
        if not normalized_key:
            return _json_error("Field `key` cannot be empty")
        if PlatformSetting.objects.exclude(id=row.id).filter(key=normalized_key).exists():
            return _json_error(f"Setting key `{normalized_key}` already exists", status=409)
        row.key = normalized_key

    if "value" in payload:
        row.value = payload["value"]

    row.save()
    return JsonResponse({"ok": True, "doc": _serialize_setting(row)})
