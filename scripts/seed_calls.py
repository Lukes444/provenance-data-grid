"""Make paid x402 calls across ALL endpoints to build on-chain transaction history.

Usage:
  export CDP_API_KEY_ID="your-key-id"
  export CDP_API_KEY_SECRET="your-key-secret"
  export CDP_WALLET_SECRET="your-wallet-secret"
  python scripts/seed_calls.py
  python scripts/seed_calls.py --rounds 3    # run 3 rounds
"""

import asyncio
import sys
from cdp import CdpClient
from cdp.evm_local_account import EvmLocalAccount
from x402 import x402Client
from x402.http.clients import x402HttpxClient
from x402.mechanisms.evm import EthAccountSigner
from x402.mechanisms.evm.exact import ExactEvmScheme

BASE = "https://pdg.neprovenance.com"

ENDPOINTS = [
    # Market data
    (f"{BASE}/price/crypto/btc", "$0.002"),
    (f"{BASE}/price/crypto/eth", "$0.002"),
    (f"{BASE}/price/crypto/sol", "$0.002"),
    (f"{BASE}/price/crypto", "$0.002"),
    (f"{BASE}/price/stock/AAPL", "$0.003"),
    (f"{BASE}/price/stock/MSFT", "$0.003"),
    (f"{BASE}/price/verified/crypto/btc", "$0.010"),
    # Weather
    (f"{BASE}/weather/42.36,-71.06", "$0.002"),
    (f"{BASE}/weather/40.71,-74.01", "$0.002"),
    (f"{BASE}/weather-us/42.36,-71.06", "$0.002"),
    (f"{BASE}/weather-us/40.71,-74.01", "$0.002"),
    # News
    (f"{BASE}/news/search?q=bitcoin", "$0.003"),
    (f"{BASE}/news/search?q=AI+agents", "$0.003"),
    (f"{BASE}/news/headlines?topic=BUSINESS", "$0.003"),
    (f"{BASE}/news/headlines?topic=TECHNOLOGY", "$0.003"),
    # Web
    (f"{BASE}/web/extract?url=https://example.com", "$0.002"),
    (f"{BASE}/web/search?q=x402+protocol", "$0.005"),
    # Entity verification
    (f"{BASE}/entity/search?name=Apple&state=NY", "$0.005"),
    (f"{BASE}/entity/search?name=Google&state=CA", "$0.005"),
    (f"{BASE}/entity/federal?name=Lockheed+Martin", "$0.008"),
    (f"{BASE}/sanctions/screen?name=John+Smith", "$0.005"),
    (f"{BASE}/sanctions/screen?name=test", "$0.005"),
    # Healthcare providers
    (f"{BASE}/provider/search?name=smith&state=MA", "$0.005"),
    (f"{BASE}/provider/search?name=jones&state=NY", "$0.005"),
    (f"{BASE}/provider/at-address?address=123+Main+St&city=Boston&state=MA", "$0.005"),
    # SEC
    (f"{BASE}/company/320193", "$0.005"),
    (f"{BASE}/company/320193/financials", "$0.008"),
    # Address
    (f"{BASE}/address/enrich?address=123+Main+St&city=Boston&state=MA", "$0.008"),
    # Chain reads
    (f"{BASE}/chain/gas?chain=base", "$0.001"),
    (f"{BASE}/chain/balance/0x0000000000000000000000000000000000000001?chain=base", "$0.002"),
    # Prediction markets
    (f"{BASE}/market/search?q=election", "$0.003"),
    (f"{BASE}/market/search?q=bitcoin+price", "$0.003"),
    # Intelligence (premium)
    (f"{BASE}/intelligence/entity?name=Apple&state=CA", "$0.025"),
]


async def main():
    rounds = 2
    if "--rounds" in sys.argv:
        idx = sys.argv.index("--rounds")
        rounds = int(sys.argv[idx + 1])

    async with CdpClient() as cdp:
        account = await cdp.evm.get_or_create_account(name="pdg-self-test")
        signer = EthAccountSigner(EvmLocalAccount(account))
        print(f"Wallet: {signer.address}")

        payment_client = x402Client()
        payment_client.register("eip155:8453", ExactEvmScheme(signer))

        cost_per_round = sum(float(e[1].replace("$", "")) for e in ENDPOINTS)
        total_cost = cost_per_round * rounds
        total_calls = len(ENDPOINTS) * rounds
        print(f"{len(ENDPOINTS)} endpoints x {rounds} rounds = {total_calls} paid calls (~${total_cost:.3f} total)")
        print()

        success = 0
        fail = 0

        async with x402HttpxClient(payment_client) as http:
            for round_num in range(1, rounds + 1):
                print(f"--- Round {round_num}/{rounds} ---")
                for url, price in ENDPOINTS:
                    path = url.replace(BASE, "").split("?")[0]
                    try:
                        resp = await http.get(url)
                        await resp.aread()
                        if resp.status_code == 200:
                            print(f"  OK   {price}  {path}")
                            success += 1
                        else:
                            print(f"  {resp.status_code}  {price}  {path}")
                            fail += 1
                    except Exception as e:
                        print(f"  FAIL {price}  {path}: {e}")
                        fail += 1
                print()

        print(f"Done: {success} succeeded, {fail} failed out of {total_calls} calls")
        print(f"Each settlement builds on-chain history for Agentic.Market ranking.")


asyncio.run(main())
