import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.environ["NRP_API_KEY"].strip(),
    base_url=os.environ["NRP_BASE_URL"].strip(),
)

print("Models available to your key:")
for model in client.models.list().data:
    print(" -", model.id)

reply = client.chat.completions.create(
    model=os.environ["NRP_MODEL"].strip(),
    messages=[{"role": "user", "content": "Reply with the single word: ready"}],
)
print("\nTest reply:", reply.choices[0].message.content)
