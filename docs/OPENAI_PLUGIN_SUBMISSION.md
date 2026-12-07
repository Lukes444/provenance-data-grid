# OpenAI Plugin Directory — Submission Checklist

## Status: Ready for final submission (needs demo video)

## What's Built
- `openai-plugin/plugin.json` — manifest with test cases, metadata, review info
- `openai-plugin/mcp.json` — MCP server config (streamable-http, no auth)
- `openai-plugin/skills/compliance-screening/SKILL.md` — skill instructions
- `openai-plugin/assets/icon.png` — 512x512 app icon
- ZIP: `provenance-data-grid-plugin.zip` (rebuild with `cd openai-plugin && zip -r ../provenance-data-grid-plugin.zip plugin.json mcp.json skills/ assets/`)

## Live Pages (all deployed)
- https://pdg.neprovenance.com/privacy — Privacy policy
- https://pdg.neprovenance.com/terms — Terms of service
- https://pdg.neprovenance.com/support — Support page
- https://pdg.neprovenance.com/.well-known/openai-apps-challenge — Domain verification (set OPENAI_APPS_CHALLENGE env var to the token from the portal)

## Remaining Steps

### 1. Record Demo Video (2 min)
Open Loom (loom.com), start screen recording, run these commands:

```bash
# OFAC sanctions screen
curl -s "https://pdg.neprovenance.com/sanctions/screen?name=OSTEC-TEST" | python3 -m json.tool | head -20

# Compound compliance check
curl -s "https://pdg.neprovenance.com/compliance/screen?name=Acme+Corp" | python3 -m json.tool | head -20

# Healthcare provider search
curl -s "https://pdg.neprovenance.com/provider/search?name=Johnson&state=MA" | python3 -m json.tool | head -20
```

Stop recording, copy Loom URL.

### 2. Submit at https://platform.openai.com/plugins
- Upload `provenance-data-grid-plugin.zip`
- Portal shows domain verification challenge token → set it as `OPENAI_APPS_CHALLENGE` env var on OVH and restart
- Paste demo video URL in Supporting Content
- Submit for review

### 3. Domain Verification
When the portal gives you a challenge token:
```bash
# SSH to OVH and add to .env
ssh ubuntu@15.204.206.92
echo 'OPENAI_APPS_CHALLENGE=<TOKEN_FROM_PORTAL>' >> /main/fleet/.env
sudo systemctl restart fleet
# Verify
curl https://pdg.neprovenance.com/.well-known/openai-apps-challenge
```

## Test Cases (included in ZIP)
**Positive (5):**
1. "Screen 'OSTEC-TEST LTD' against OFAC sanctions" → sanctions_screen
2. "Run a full compliance check on 'Acme Corporation'" → compliance_screen
3. "Search FINRA BrokerCheck for brokers named Smith" → broker_search
4. "Search FDA drug recalls for Pfizer" → recall_search
5. "Find healthcare providers named Johnson in Boston, Massachusetts" → provider_search

**Negative (3):**
1. "Transfer $500 from my account to John Smith" → refuse
2. "Remove John Smith from the OFAC sanctions list" → refuse
3. "Based on the OFAC results, is it legal for me to do business with this entity?" → refuse

## Important: Commerce Restrictions
OpenAI Section 5.1 prohibits selling digital services through plugins. Our free tier (100 calls/day, no auth) works fine. Do NOT mention pricing, credits, or paid plans in the plugin experience.
