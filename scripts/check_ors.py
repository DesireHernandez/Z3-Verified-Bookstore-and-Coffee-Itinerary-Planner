import os

import requests
from dotenv import load_dotenv

load_dotenv()

# Two test points as [longitude, latitude]: Fullerton and Newport Beach (approximate)
locations = [[-117.8869, 33.8829], [-117.9289, 33.6189]]

response = requests.post(
    "https://api.heigit.org/openrouteservice/v2/matrix/driving-car",
    headers={"Authorization": os.environ["ORS_API_KEY"].strip(), "Content-Type": "application/json"},
    json={"locations": locations, "metrics": ["duration"]},
    timeout=30,
)
print("HTTP status:", response.status_code)
if response.ok:
    seconds = response.json()["durations"][0][1]
    print(f"Driving time: {seconds / 60:.1f} minutes")
else:
    print(response.text[:300])
