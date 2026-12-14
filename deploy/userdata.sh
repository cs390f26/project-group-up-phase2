#!/bin/bash
# Installs and starts the Find-a-Time API on an EC2 instance.
# The launch template clones the repo into /opt/findatime and exports
# AWS_DEFAULT_REGION, EVENTS_TABLE_NAME and CORS_ORIGINS before running this.
# Output is saved to /var/log/cloud-init-output.log.

set -euo pipefail

cd /opt/findatime

dnf install -y python3.11 python3.11-pip

python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -e .

cat > /etc/findatime.env <<ENV
APP_ENV=production
AWS_DEFAULT_REGION=${AWS_DEFAULT_REGION}
EVENTS_TABLE_NAME=${EVENTS_TABLE_NAME}
CORS_ORIGINS=${CORS_ORIGINS}
ENV

useradd --system --no-create-home --shell /sbin/nologin findatime

cp deploy/findatime.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now findatime.service