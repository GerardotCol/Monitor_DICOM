from pingram import Pingram
import asyncio

async def send_notification():
    async with Pingram(api_key="pingram_sk_eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiJrZXlfOWQ4Y2U1ZWM1MWQwZDg3ZTZkZTI1ZmMxMzk5ZmY0MDIiLCJ2ZXJzaW9uIjoxLCJhY2NvdW50SWQiOiJvNHMzMTJuMGJrdnFpc2RoOXl6OGdheGcxNCIsImtleVR5cGUiOiJzZWNyZXQiLCJlbnZpcm9ubWVudElkIjoibzRzMzEybjBia3ZxaXNkaDl5ejhnYXhnMTQifQ.CP2PzZ7DkmSoVX-fdUjkZkd2UnY7b74KSIO-Hx3e1mI", base_url="https://api.pingram.io") as client:
        response = await client.send({
            "type": "email_compose_preview",
            "to": {
                "email": "gcollado@impulsomexicano.com"
            },
            "email": {
                "subject": "System is DOWN",
                "html": "<p>PACS echo went wrong <strong>Hostaname </strong></p>",
                "senderName": "Pingram",
                "senderEmail": "noreply@pingram.io"
            }
        })
        print(response)

asyncio.run(send_notification())