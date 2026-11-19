#!/bin/bash
# Start Fleet API server
# Usage: bash scripts/start.sh [--dev] [--monitor]

set -e
cd "$(dirname "$0")/.."

# Activate venv
source .venv/bin/activate

# Check .env exists
if [ ! -f .env ]; then
    echo "ERROR: .env file not found. Copy from config/.env.example and fill in your keys."
    exit 1
fi

# Check database
if ! pg_isready -q 2>/dev/null; then
    echo "ERROR: PostgreSQL is not running."
    exit 1
fi

# Parse args
DEV_MODE=false
MONITOR=false
for arg in "$@"; do
    case $arg in
        --dev) DEV_MODE=true ;;
        --monitor) MONITOR=true ;;
    esac
done

if [ "$DEV_MODE" = true ]; then
    echo "Starting Fleet in dev mode (auto-reload)..."
    uvicorn app:app --host 0.0.0.0 --port 8402 --reload --log-level debug
else
    echo "Starting Fleet..."

    # Start the API server
    uvicorn app:app --host 0.0.0.0 --port 8402 --log-level info &
    SERVER_PID=$!
    echo "  API server: PID $SERVER_PID (port 8402)"

    # Optionally start the health monitor
    if [ "$MONITOR" = true ]; then
        sleep 2
        python scripts/health_monitor.py &
        MONITOR_PID=$!
        echo "  Health monitor: PID $MONITOR_PID"
    fi

    echo ""
    echo "Fleet is running."
    echo "  API:     http://localhost:8402"
    echo "  Docs:    http://localhost:8402/docs"
    echo "  Health:  http://localhost:8402/health"
    echo "  Metrics: http://localhost:8402/metrics"
    echo ""

    # Wait for the server process
    wait $SERVER_PID
fi
