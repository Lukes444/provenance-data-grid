#!/usr/bin/env bash
# Publish pdg-mcp (version in mcp_server/pyproject.toml) to PyPI and the MCP Registry.
# Run by Mike (it publishes publicly): bash scripts/publish_mcp.sh
# Uses ~/.pypirc for PyPI and the saved mcp-publisher login.
set -euo pipefail
cd "$(dirname "$0")/.."
VER=$(grep -m1 '^version' mcp_server/pyproject.toml | cut -d'"' -f2)
grep -q "\"version\": \"$VER\"" server.json || { echo "server.json is not at $VER"; exit 1; }
(cd mcp_server && rm -rf dist && ../.venv/bin/python -m build -q .)
/main/nep-data/.venv/bin/twine upload mcp_server/dist/pdg_mcp-"$VER"*
~/bin/mcp-publisher publish
# The hosted server card says which package version is current:
sed -i -E "s/\"version\": \"[0-9.]+\",  # pdg-mcp/\"version\": \"$VER\",  # pdg-mcp/" app.py
echo "Published pdg-mcp $VER. Check https://pypi.org/project/pdg-mcp/ and the MCP Registry. Then tell the fleet session: deploy app.py (server card version) and drop the 0.2.2 bug note from the READMEs."
