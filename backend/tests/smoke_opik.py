# NOT a pytest test — run manually inside Docker:
# docker run --rm -v $(pwd)/backend:/app -w /app --env-file .env ma-kds-backend python tests/smoke_opik.py
#
# Verifies OPIK_API_KEY, OPIK_WORKSPACE, OPIK_PROJECT_NAME are loaded correctly
# and that a streamed OpenAI call lands as a trace in Opik Cloud.

import asyncio
from openai import AsyncOpenAI
from app.telemetry import track_openai


async def main() -> None:
    client = track_openai(AsyncOpenAI())
    print("Firing smoke call (streaming)...\n")

    stream = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "Reply with exactly the text: OPIK_SMOKE_OK. Nothing else."}],
        max_tokens=10,
        stream=True,
    )

    async for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            print(delta, end="", flush=True)

    print("\n\nDone. Check your Opik Cloud dashboard for the trace.")


if __name__ == "__main__":
    asyncio.run(main())
