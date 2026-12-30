import asyncio
import os

import oathtool
from aiohttp import ClientSession


async def main():
    email = os.environ["MONARCH_EMAIL"]
    password = os.environ["MONARCH_PASSWORD"]
    mfa_secret = os.environ["MONARCH_MFA_SECRET"]

    headers = {
        "Accept": "application/json",
        "Client-Platform": "web",
        "Content-Type": "application/json",
        "User-Agent": "MonarchMoneyAPI (https://github.com/hammem/monarchmoney)",
    }
    data = {
        "password": password,
        "supports_mfa": True,
        "trusted_device": False,
        "username": email,
        "totp": oathtool.generate_otp(mfa_secret),
    }

    async with ClientSession(headers=headers) as session:
        async with session.post(
            "https://api.monarchmoney.com/auth/login/", json=data
        ) as resp:
            print("status:", resp.status)
            print("reason:", resp.reason)
            print("headers:")
            for k, v in resp.headers.items():
                print(f"  {k}: {v}")
            body = await resp.text()
            print("body:", body[:2000])


asyncio.run(main())
