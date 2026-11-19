#!/bin/bash
# Deploy Fleet to OVH production server
# Usage: bash scripts/deploy_ovh.sh
#
# Prerequisites:
# - SSH access to OVH: ssh ubuntu@15.204.206.92
# - .env file with production keys ready locally
# - NPPES data loaded locally (will push the loader script)
#
# This script:
# 1. Syncs code to OVH
# 2. Sets up Python venv on OVH
# 3. Creates fleet schema
# 4. Loads NPPES data (or transfers from local dump)
# 5. Sets up systemd service for auto-restart
# 6. Verifies health endpoint

set -e

OVH_HOST="ubuntu@15.204.206.92"
REMOTE_DIR="/main/fleet"
LOCAL_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "=== Fleet OVH Deployment ==="
echo "Local: $LOCAL_DIR"
echo "Remote: $OVH_HOST:$REMOTE_DIR"
echo ""

# 1. Sync code (exclude venv, data, and secrets)
echo "[1/6] Syncing code to OVH..."
ssh $OVH_HOST "mkdir -p $REMOTE_DIR"
rsync -avz --delete \
    --exclude '.venv/' \
    --exclude 'data/' \
    --exclude '.env' \
    --exclude '__pycache__/' \
    --exclude '.git/' \
    --exclude '*.pyc' \
    "$LOCAL_DIR/" "$OVH_HOST:$REMOTE_DIR/"

# 2. Push .env separately (never in rsync --delete)
echo "[2/6] Pushing production .env..."
if [ -f "$LOCAL_DIR/.env" ]; then
    scp "$LOCAL_DIR/.env" "$OVH_HOST:$REMOTE_DIR/.env"
else
    echo "  WARNING: No .env file found locally. Create one from config/.env.example"
fi

# 3. Set up Python venv on OVH
echo "[3/6] Setting up Python environment on OVH..."
ssh $OVH_HOST "cd $REMOTE_DIR && python3 -m venv .venv && source .venv/bin/activate && pip install -q -r requirements.txt"

# 4. Create fleet schema on OVH PostgreSQL
echo "[4/6] Creating fleet schema..."
ssh $OVH_HOST "psql -d neprovenance -c 'CREATE SCHEMA IF NOT EXISTS fleet;'"

# 5. Load data on OVH
echo "[5/6] Loading data on OVH..."

# SEC tickers
echo "  Loading SEC tickers..."
ssh $OVH_HOST "mkdir -p $REMOTE_DIR/data"
scp "$LOCAL_DIR/data/sec_company_tickers.json" "$OVH_HOST:$REMOTE_DIR/data/"
scp "$LOCAL_DIR/data/ofac_sdn.csv" "$OVH_HOST:$REMOTE_DIR/data/"
ssh $OVH_HOST "cd $REMOTE_DIR && source .venv/bin/activate && python scripts/load_sec_tickers.py && python scripts/load_ofac.py"

# NPPES — dump from local and restore on OVH (faster than re-downloading)
echo "  Dumping NPPES from local DB..."
pg_dump -h /var/run/postgresql -d neprovenance --schema=fleet -t fleet.nppes_providers --data-only -Fc -f /tmp/fleet_nppes.dump 2>/dev/null
echo "  Pushing to OVH..."
scp /tmp/fleet_nppes.dump "$OVH_HOST:/tmp/fleet_nppes.dump"
echo "  Restoring on OVH..."
ssh $OVH_HOST "
cd $REMOTE_DIR && source .venv/bin/activate &&
psql -d neprovenance -c \"$(cat scripts/load_nppes.py | grep -A 15 'CREATE TABLE' | head -15)\" 2>/dev/null;
pg_restore -d neprovenance --data-only /tmp/fleet_nppes.dump 2>/dev/null;
rm /tmp/fleet_nppes.dump
"

# 6. Set up systemd service
echo "[6/6] Setting up systemd service..."
ssh $OVH_HOST "sudo tee /etc/systemd/system/fleet.service > /dev/null << 'UNIT'
[Unit]
Description=Fleet Agent Data Services
After=network.target postgresql.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=$REMOTE_DIR
Environment=PATH=$REMOTE_DIR/.venv/bin:/usr/local/bin:/usr/bin
ExecStart=$REMOTE_DIR/.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8402 --log-level info
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable fleet
sudo systemctl restart fleet
"

# Wait and verify
sleep 3
echo ""
echo "=== Verifying deployment ==="
ssh $OVH_HOST "curl -s http://127.0.0.1:8402/health | python3 -m json.tool"

echo ""
echo "=== Deployment complete ==="
echo "Fleet is running on OVH at port 8402"
echo "Next: Set up Cloudflare Tunnel or nginx reverse proxy to expose externally"
