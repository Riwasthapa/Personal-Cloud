
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / '.env')

TAILSCALE_API_BASE = "https://api.tailscale.com/api/v2"
TAILSCALE_TOKEN_URL = f"{TAILSCALE_API_BASE}/oauth/token"


def get_access_token():
    """
    Obtain an OAuth access token from Tailscale.
    """

    client_id = os.getenv("client_id")
    client_secret = os.getenv("client_secret")

    if not client_id or not client_secret:
        raise RuntimeError(
            "Tailscale OAuth credentials are missing. "
            "Check your .env file."
        )

    response = requests.post(
        TAILSCALE_TOKEN_URL,
        data={
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": "devices:core",
        },
        timeout=15,
    )

    response.raise_for_status()

    token_data = response.json()

    access_token = token_data.get("access_token")

    if not access_token:
        raise RuntimeError(
            "Tailscale did not return an access token."
        )

    return access_token
