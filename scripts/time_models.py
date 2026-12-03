import os
import time

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.environ["NRP_API_KEY"].strip(),
    base_url=os.environ["NRP_BASE_URL"].strip(),
    timeout=120,
    max_retries=0,
)

PROMPT = 'Return ONLY JSON: {"stops": [{"venue_id": "bk_005", "arrive": "10:00", "depart": "10:45"}]}'

for model in ["qwen3-small", "gpt-oss", "gemma", "qwen3"]:
    started = time.perf_counter()
    try:
        reply = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": PROMPT}],
            max_tokens=500,
        )
        text = (reply.choices[0].message.content or "").strip().replace("\n", " ")[:70]
        print(f"{model:12} {time.perf_counter() - started:5.1f}s  {text}")
    except Exception as error:
        print(f"{model:12} {time.perf_counter() - started:5.1f}s  FAILED: {str(error)[:60]}")
