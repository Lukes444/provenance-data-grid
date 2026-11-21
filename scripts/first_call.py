"""Make the first paid x402 call to Provenance Data Grid to trigger Agentic.Market indexing.

Usage:
  export CDP_API_KEY_ID="your-key-id"
  export CDP_API_KEY_SECRET="your-key-secret"
  export CDP_WALLET_SECRET="your-wallet-secret"
  python scripts/first_call.py
"""

import asyncio
from cdp import CdpClient
from cdp.evm_local_account import EvmLocalAccount
from x402 import x402Client
from x402.http.clients import x402HttpxClient
from x402.mechanisms.evm import EthAccountSigner
from x402.mechanisms.evm.exact import ExactEvmScheme


async def main():
    async with CdpClient() as cdp:
        account = await cdp.evm.get_or_create_account(name="pdg-self-test")
        signer = EthAccountSigner(EvmLocalAccount(account))
        print(f"Wallet address: {signer.address}")
        print("If this wallet has no USDC on Base, send $1 USDC (Base network) to it first.")
        print()

        payment_client = x402Client()
        payment_client.register("eip155:8453", ExactEvmScheme(signer))  # Base mainnet

        print("Making paid call to https://pdg.neprovenance.com/price/crypto/btc ...")
        async with x402HttpxClient(payment_client) as http:
            resp = await http.get("https://pdg.neprovenance.com/price/crypto/btc")
            await resp.aread()

        print(f"Status: {resp.status_code}")
        print(f"Body: {resp.text[:500]}")

        if resp.status_code == 200:
            print()
            print("SUCCESS! Payment settled. Agentic.Market will auto-index your endpoints.")
        elif resp.status_code == 402:
            print()
            print("Payment failed — wallet likely has no USDC. Send USDC on Base to the address above.")


asyncio.run(main())
