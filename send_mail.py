import asyncio

from pingram import Pingram


API_KEY = "pingram_sk_eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiJrZXlfOWQ4Y2U1ZWM1MWQwZDg3ZTZkZTI1ZmMxMzk5ZmY0MDIiLCJ2ZXJzaW9uIjoxLCJhY2NvdW50SWQiOiJvNHMzMTJuMGJrdnFpc2RoOXl6OGdheGcxNCIsImtleVR5cGUiOiJzZWNyZXQiLCJlbnZpcm9ubWVudElkIjoibzRzMzEybjBia3ZxaXNkaDl5ejhnYXhnMTQifQ.CP2PzZ7DkmSoVX-fdUjkZkd2UnY7b74KSIO-Hx3e1mI"
TO_EMAIL = "gcollado@impulsomexicano.com"


async def send_notification(host_name, status, ip, to_email=TO_EMAIL):
    """Send an email notification when a host changes state."""
    subject = f"Host {status}: {host_name}"
    html = (
        "<p>Se detectó un cambio de estado del host.</p>"
        f"<p><strong>Host:</strong> {host_name}<br>"
        f"<strong>Estado:</strong> {status}<br>"
        f"<strong>IP:</strong> {ip}</p>"
    )

    async with Pingram(api_key=API_KEY, base_url="https://api.pingram.io") as client:
        return await client.send({
            "type": "email_compose_preview",
            "to": {"email": to_email},
            "email": {
                "subject": subject,
                "html": html,
                "senderName": "PACS Monitor",
                "senderEmail": "noreply@pingram.io",
            },
        })


if __name__ == "__main__":
    asyncio.run(send_notification("Ejemplo", "DOWN", "192.168.0.1"))