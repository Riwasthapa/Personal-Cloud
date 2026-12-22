
import os
import requests

from tailscale_integration.api import get_access_token


TAILSCALE_API_BASE = "https://api.tailscale.com/api/v2"


def get_devices():
    """
    Retrieve devices registered in the configured Tailnet.
    """

    tailnet = os.getenv("TAILSCALE_TAILNET", "-")
    access_token = get_access_token()

    url = f"{TAILSCALE_API_BASE}/tailnet/{tailnet}/devices"

    response = requests.get(
        url,
        headers={
            "Authorization": f"Bearer {access_token}"
        },
        timeout=15,
    )

    response.raise_for_status()

    return response.json().get("devices", [])
