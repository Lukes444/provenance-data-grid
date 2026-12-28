"""Pay once for every x402 endpoint PDG lists, so the CDP facilitator records
real settlements and the Coinbase x402 Bazaar indexes the endpoints.

The endpoint list and prices come from the live /.well-known/x402, so this
script cannot drift from what the server charges. Money goes from the CDP
buyer account "pdg-self-test" to PDG's own settlement wallet.

Run it from the fleet folder with the CDP credentials in the environment:

  export CDP_API_KEY_ID=...        # same values as COINBASE_CDP_API_KEY in .env
  export CDP_API_KEY_SECRET=...    # COINBASE_CDP_API_SECRET in .env
  export CDP_WALLET_SECRET=...     # CDP portal > Server Wallet > Wallet Secret
  .venv/bin/python scripts/seed_calls.py            # dry run: list and total
  .venv/bin/python scripts/seed_calls.py --pay      # pay once per endpoint

It stops before paying if the total is over --max-usd (default 0.30).
"""

import argparse
import asyncio
import sys

import httpx

BASE = "https://pdg.neprovenance.com"

# A working request for each listed resource. If the server lists a resource
# that is missing here, the script stops and says so.
SAMPLES = {
    "/price/crypto/{symbol}": "/price/crypto/btc",
    "/price/stock/{ticker}": "/price/stock/AAPL",
    "/price/verified/crypto/{symbol}": "/price/verified/crypto/btc",
    "/price/crypto": "/price/crypto?limit=5",
    "/weather/{coordinates}": "/weather/42.36,-71.06",
    "/weather-us/{coordinates}": "/weather-us/42.36,-71.06",
    "/news/search": "/news/search?q=OFAC+sanctions",
    "/news/headlines": "/news/headlines?topic=BUSINESS",
    "/web/extract": "/web/extract?url=https://example.com",
    "/web/extract-batch": ("POST", "/web/extract-batch", {"urls": ["https://example.com"]}),
    "/web/search": "/web/search?q=OFAC+screening+API",
    "/entity/search": "/entity/search?name=Acme&state=NY",
    "/sanctions/screen": "/sanctions/screen?name=Acme+Corp&subject=organization",
    "/compliance/screen": "/compliance/screen?name=Acme+Corp&subject=organization",
    "/broker/search": "/broker/search?name=Acme+Securities&subject=organization",
    "/recall/search": "/recall/search?query=metformin&type=drug",
    "/provider/search": "/provider/search?name=smith&state=MA",
    "/provider/at-address": "/provider/at-address?address=55+Fruit+St&city=Boston&state=MA",
    "/company/{cik}": "/company/320193",
    "/company/{cik}/financials": "/company/320193/financials",
    "/intelligence/entity": "/intelligence/entity?name=Apple&state=CA",
    "/address/enrich": "/address/enrich?address=55+Fruit+St&city=Boston&state=MA",
    "/chain/balance/{address}": "/chain/balance/0x0000000000000000000000000000000000000001?chain=base",
    "/chain/gas": "/chain/gas?chain=base",
    "/chain/tx/{tx_hash}": "/chain/tx/0x5c504ed432cb51138bcf09aa5e8a410dd4a1e204ef84bfed1be16dfba1b22060?chain=base",
    "/market/search": "/market/search?q=election",
    "/market/quote/{market_id}": None,  # filled from a live /market/search result
    "/workflow/vendor-check": "/workflow/vendor-check?name=Acme+Corp&state=NY&subject=organization",
    "/workflow/provider-verify": "/workflow/provider-verify?npi=1003014952&subject=organization",
}


def live_resources() -> list[tuple[str, float]]:
    d = httpx.get(f"{BASE}/.well-known/x402", timeout=30).json()
    out = []
    for r in d["resources"]:
        path = r["resource"].replace(BASE, "")
        out.append((path, int(r["accepts"][0]["amount"]) / 1e6))
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pay", action="store_true", help="actually pay (default is a dry run)")
    ap.add_argument("--max-usd", type=float, default=0.30)
    args = ap.parse_args()

    resources = live_resources()
    missing = [p for p, _ in resources if p not in SAMPLES]
    if missing:
        print("No sample request for:", ", ".join(missing), "- add them to SAMPLES first.")
        return 1
    total = sum(price for _, price in resources)
    print(f"{len(resources)} listed endpoints, ${total:.3f} to pay once each.")
    if total > args.max_usd:
        print(f"Over the ${args.max_usd:.2f} cap. Not paying.")
        return 1
    if not args.pay:
        for p, price in resources:
            print(f"  ${price:<6g} {p}")
        print("Dry run. Add --pay to pay.")
        return 0

    from cdp import CdpClient
    from cdp.evm_local_account import EvmLocalAccount
    from x402 import x402Client
    from x402.http.clients import x402HttpxClient
    from x402.mechanisms.evm import EthAccountSigner
    from x402.mechanisms.evm.exact import ExactEvmScheme

    # The first 10 calls a day from an IP are free and are not paid, so use
    # them up first; after that every call below gets a 402 and is paid.
    async with httpx.AsyncClient(timeout=30) as plain:
        for _ in range(10):
            await plain.get(f"{BASE}/chain/gas?chain=base")

    ok = paid = 0
    market_id = None
    async with CdpClient() as cdp:
        account = await cdp.evm.get_or_create_account(name="pdg-self-test")
        signer = EthAccountSigner(EvmLocalAccount(account))
        print(f"Buyer wallet: {signer.address}")
        client = x402Client()
        client.register("eip155:8453", ExactEvmScheme(signer))
        async with x402HttpxClient(client) as http:
            for path, price in resources:
                sample = SAMPLES[path] or f"/market/quote/{market_id or '516710'}"
                try:
                    if isinstance(sample, tuple):
                        _, url, body = sample
                        resp = await http.post(BASE + url, json=body)
                    else:
                        resp = await http.get(BASE + sample)
                    await resp.aread()
                    settled = any(h.lower() in ("payment-response", "x-payment-response") for h in resp.headers)
                    paid += settled
                    ok += resp.status_code == 200
                    print(f"  {resp.status_code} {'PAID' if settled else 'not paid'} ${price:g} {path}")
                    if path == "/market/search" and resp.status_code == 200:
                        for m in (resp.json().get("data") or {}).get("results", []):
                            market_id = market_id or m.get("id") or m.get("market_id")
                except Exception as e:
                    print(f"  FAIL ${price:g} {path}: {e}")
    print(f"Done: {ok} of {len(resources)} returned 200, {paid} settled.")
    return 0 if paid == len(resources) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
