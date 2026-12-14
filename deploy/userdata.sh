#!/bin/bash
# Find-a-Time managed API installer
# The launch template installs Git and checks out this revision as root.
# cloud-init captures this script's output in /var/log/cloud-init-output.log.
set -euo pipefail
trap 'echo "API installation failed at line $LINENO" >&2' ERR
cd /opt/findatime
echo "Installing Find-a-Time revision $(git rev-parse HEAD)"
dnf install -y python3.11 python3.11-pip

# pyproject.toml declares the runtime dependencies. Keep test tools off EC2.
python3.11 -m venv .venv
.venv/bin/python -m pip install .

# Only non-secret settings go here. Boto3 obtains credentials from the EC2 role.
cat > /etc/findatime.env <<ENV
APP_ENV=production
AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION:?}
EVENTS_TABLE_NAME=${EVENTS_TABLE_NAME:?}
CORS_ORIGINS=${CORS_ORIGINS:?}
ENV

# Run the API under a dedicated account without login or sudo permissions.
id findatime >/dev/null 2>&1 || useradd --system --no-create-home --shell /sbin/nologin findatime
install -m 0644 deploy/findatime.service /etc/systemd/system/findatime.service
systemctl daemon-reload
systemctl enable --now findatime.service

# A successful /health also verifies access to the shared Events table.
for attempt in {1..30}; do
    if curl -fsS --max-time 3 http://127.0.0.1:5001/health; then
        echo "Find-a-Time API is healthy"
        exit 0
    fi
    sleep 2
done
journalctl -u findatime.service -n 50 --no-pager
exit 1
