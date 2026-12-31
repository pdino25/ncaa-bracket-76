#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="$(command -v python3)"
LOG_FILE="${PROJECT_DIR}/data/cron.log"
CRON_LINE="0 9 * * * cd \"${PROJECT_DIR}\" && ${PYTHON_BIN} \"${PROJECT_DIR}/scripts/update_rpi.py\" >> \"${LOG_FILE}\" 2>&1"

mkdir -p "${PROJECT_DIR}/data"

# Install/replace the entry cleanly with CRON_TZ=America/New_York so DST is respected
TMP_CRON="$(mktemp)"
crontab -l 2>/dev/null | grep -v "update_rpi.py" | grep -v "^CRON_TZ=America/New_York$" > "${TMP_CRON}" || true
{
  echo "CRON_TZ=America/New_York"
  echo "${CRON_LINE}"
} >> "${TMP_CRON}"
crontab "${TMP_CRON}"
rm -f "${TMP_CRON}"

echo "Installed daily 9:00 AM ET cron job:"
crontab -l | grep -E "CRON_TZ|update_rpi.py"
