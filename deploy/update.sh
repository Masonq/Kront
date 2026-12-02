#!/usr/bin/env bash
# Автодеплой: раз в минуту проверяем GitHub, при новом коммите обновляемся и перезапускаемся.
APP=/opt/kadro
DATA=/opt/kadro-data
cd "$APP" || exit 0
git fetch -q origin kadro 2>/dev/null || exit 0
LOCAL=$(git rev-parse HEAD)
REMOTE=$(git rev-parse origin/kadro)
[ "$LOCAL" = "$REMOTE" ] && exit 0
git reset -q --hard origin/kadro
NEW=$(sha256sum requirements.txt | cut -d' ' -f1)
if [ "$NEW" != "$(cat "$DATA/.req_hash" 2>/dev/null)" ]; then
  "$APP/.venv/bin/pip" install -q -r requirements.txt && echo "$NEW" > "$DATA/.req_hash"
fi
systemctl restart kadro
echo "$(date '+%F %T') $REMOTE" >> "$DATA/deploy.log"
