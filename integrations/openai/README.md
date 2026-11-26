# Provenance Data Grid — OpenAI Custom GPT

Use the `actions.json` schema to create a custom GPT with 10 data tools.

## Setup

1. Go to chat.openai.com → Explore GPTs → Create
2. Configure → Actions → Create new action
3. Paste the contents of `actions.json`
4. Auth: API Key, header `X-API-Key` (optional — free tier gives 100 calls/day)

**Suggested name:** Company Research Assistant

**Suggested instructions:**
You have access to data tools via Provenance Data Grid. Use entity_search for company lookups, sanctions_screen for OFAC compliance, company financials for SEC data. Always cite sources.

## Pricing

- Free: 100 calls/day, no API key
- API Key: credits from $5 at https://pdg.neprovenance.com/billing/plans
