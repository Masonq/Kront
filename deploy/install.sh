#!/usr/bin/env bash
# Установка Kadro на сервер (Ubuntu 24.04). Запуск: bash install.sh
set -e
REPO="${KADRO_REPO:-https://github.com/Masonq/Kront.git}"
APP=/opt/kadro
DATA=/opt/kadro-data
IP=$(curl -s4 https://api.ipify.org || hostname -I | awk '{print $1}')
DOMAIN="kadro.$(echo "$IP" | tr . -).sslip.io"
step() { echo "OK $1"; }

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null
apt-get install -y -qq git ffmpeg python3-venv python3-pip nginx certbot python3-certbot-nginx fontconfig >/dev/null
step "пакеты"

if [ -d "$APP/.git" ]; then git -C "$APP" fetch -q origin kadro && git -C "$APP" reset -q --hard origin/kadro; else git clone -q -b kadro "$REPO" "$APP"; fi
mkdir -p "$DATA/media"
step "код"

# пароль панели (создаётся один раз)
PASS=$(grep -oP 'KADRO_INIT_PASSWORD=\K.+' /etc/kadro.env 2>/dev/null || tr -dc 'a-z0-9' </dev/urandom | head -c 10)

# свободный порт
PORT=8130
if [ -f /etc/kadro.env ]; then PORT=$(grep -oP 'KADRO_PORT=\K\d+' /etc/kadro.env || echo 8130); fi
if ! systemctl is-active --quiet kadro; then
  while ss -ltn | grep -q ":$PORT "; do PORT=$((PORT+1)); done
fi
cat > /etc/kadro.env <<EOF
KADRO_DATA=$DATA
KADRO_PORT=$PORT
KADRO_PUBLIC_URL=https://$DOMAIN
KADRO_INIT_PASSWORD=$PASS
EOF
chmod 600 /etc/kadro.env
step "порт $PORT"

python3 -m venv "$APP/.venv"
"$APP/.venv/bin/pip" install -q --upgrade pip >/dev/null
"$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
sha256sum "$APP/requirements.txt" | cut -d' ' -f1 > "$DATA/.req_hash"
step "python"

cat > /etc/systemd/system/kadro.service <<EOF
[Unit]
Description=Kadro studio
After=network.target

[Service]
EnvironmentFile=/etc/kadro.env
WorkingDirectory=$APP
ExecStart=$APP/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port \${KADRO_PORT} --proxy-headers --forwarded-allow-ips=127.0.0.1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/kadro-update.service <<EOF
[Unit]
Description=Kadro autodeploy

[Service]
Type=oneshot
ExecStart=/bin/bash $APP/deploy/update.sh
EOF

cat > /etc/systemd/system/kadro-update.timer <<EOF
[Unit]
Description=Kadro autodeploy every minute

[Timer]
OnBootSec=60
OnUnitActiveSec=60

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable -q --now kadro kadro-update.timer
systemctl restart kadro
step "сервис"

cat > /etc/nginx/sites-available/kadro <<EOF
server {
    listen 80;
    server_name $DOMAIN;
    client_max_body_size 160m;

    location /media/ {
        alias $DATA/media/;
        add_header Access-Control-Allow-Origin *;
        expires 7d;
    }
    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_read_timeout 300s;
    }
}
EOF
ln -sf /etc/nginx/sites-available/kadro /etc/nginx/sites-enabled/kadro
nginx -t -q && systemctl reload nginx
step "nginx"

certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email --redirect -q || echo "WARN сертификат не выпущен, повтори позже"
step "https"

# модель для точных субтитров — качаем заранее в фоне
nohup "$APP/.venv/bin/python" -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8')" >/dev/null 2>&1 &

for i in $(seq 1 20); do
  if curl -sf "http://127.0.0.1:$PORT/api/state" >/dev/null; then echo "RESULT: OK https://$DOMAIN  пароль: $PASS"; exit 0; fi
  sleep 1
done
echo "RESULT: FAIL — сервис не отвечает"; journalctl -u kadro -n 30 --no-pager
