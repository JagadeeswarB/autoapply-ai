"""Structured calls to the local Ollama model."""
import json

import requests

URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3:4b"
# Ollama defaults to 4096, which a long job description can overflow.
CONTEXT_TOKENS = 8192


def ask_json(system, user, schema, max_tokens=1200, temperature=0.2):
    """Ask the model for JSON that follows schema.

    The schema also stops qwen3 from writing its reasoning into the reply.
    """
    response = requests.post(URL, timeout=420, json={
        "model": MODEL,
        "stream": False,
        "think": False,
        "format": schema,
        "options": {"temperature": temperature, "num_ctx": CONTEXT_TOKENS, "num_predict": max_tokens},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    })
    response.raise_for_status()
    data = response.json()
    if data.get("done_reason") == "length":
        raise ValueError("The model's reply was cut off.")
    return json.loads(data["message"]["content"])
