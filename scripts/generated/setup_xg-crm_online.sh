#!/usr/bin/env bash
set -euo pipefail

HOST="xg-crm.online"
NGINX_SRC="/home/dg/galaxy_core/config/nginx/sites-available/xg-crm.online.conf"
WITH_SSL="1"
SSL_EMAIL="galaxylab2020@gmail.com"

run_priv() {
  if [[ $EUID -eq 0 ]]; then
    "$@"
  elif sudo -n true 2>/dev/null; then
    sudo "$@"
  else
    echo "Need sudo privileges for: $*"
    echo "Run this script manually with sudo:"
    echo "  sudo /home/dg/galaxy_core/scripts/generated/setup_xg-crm_online.sh"
    exit 1
  fi
}

if [[ ! -f "$NGINX_SRC" ]]; then
  echo "Nginx source config not found: $NGINX_SRC"
  exit 1
fi

run_priv mkdir -p /etc/nginx/sites-enabled
run_priv ln -sf "$NGINX_SRC" "/etc/nginx/sites-enabled/${HOST}.conf"
run_priv nginx -t
run_priv systemctl reload nginx
echo "Nginx enabled for $HOST"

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
