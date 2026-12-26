"""Structured calls to the AI model the user chose: Ollama on this computer, Claude or ChatGPT.

The website needs one of the three. Every call asks for JSON that follows a schema.
"""
import json

import requests

from services import db, keys

OLLAMA_URL = "http://127.0.0.1:11434"
# Ollama defaults to 4096, which a long job description can overflow.
CONTEXT_TOKENS = 8192

# The first model of each is the default. Users can also type another model name in Settings.
PROVIDERS = {
    "ollama": {"name": "Ollama", "models": ["qwen3:4b"], "key": "", "page": "https://ollama.com/download",
               "about": "Free and private. The model runs on this computer, so nothing is sent to an AI company."},
    "claude": {"name": "Claude", "models": ["claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"],
               "key": keys.CLAUDE, "page": "https://platform.claude.com/settings/keys",
               "about": "Better writing, and light on this computer. Anthropic charges your key for each use."},
    "openai": {"name": "ChatGPT", "models": ["gpt-6.2-sol", "gpt-6.3-astra", "gpt-6.1-terra", "gpt-6-luna"],
               "key": keys.OPENAI, "page": "https://platform.openai.com/api-keys",
               "about": "Better writing, and light on this computer. OpenAI charges your key for each use."},
}


class NotReady(RuntimeError):
    """The AI model cannot be used, with a reason the user can act on."""


def provider():
    return db.get_setting("ai_provider")


def model(name=None):
    name = name or provider()
    return (db.get_setting("ai_models") or {}).get(name) or PROVIDERS[name]["models"][0]


def describe():
    name = provider()
    return f"{PROVIDERS[name]['name']} ({model(name)})" if name else "No AI model"


def is_local():
    return provider() == "ollama"


def choose(name, chosen_model=""):
    """Use this provider from now on. Call test() first."""
    models = dict(db.get_setting("ai_models") or {})
    if chosen_model:
        models[name] = chosen_model
    db.set_setting("ai_models", models)
    db.set_setting("ai_provider", name)


def ollama_models():
    """The models Ollama has downloaded, or None when Ollama is not running."""
    try:
        answer = requests.get(f"{OLLAMA_URL}/api/tags", timeout=4)
        answer.raise_for_status()
        return [item["name"] for item in answer.json().get("models", [])]
    except (requests.RequestException, ValueError):
        return None


def test(name, chosen_model):
    """Make one small call. Raises NotReady with the reason when it does not work."""
    if name == "ollama":
        have = ollama_models()
        if have is None:
            raise NotReady("Ollama is not running. Install it from https://ollama.com/download, open it, and try again.")
        if chosen_model not in have and f"{chosen_model}:latest" not in have:
            raise NotReady(f"Ollama does not have {chosen_model} yet. Run this in a terminal, then try again: "
                           f"ollama pull {chosen_model}")
    schema = {"type": "object", "properties": {"ready": {"type": "boolean"}}, "required": ["ready"]}
    _ask(name, chosen_model, "You answer in JSON.", "Say that you are ready.", schema, 400, 0.2)


def ask_json(system, user, schema, max_tokens=1200, temperature=0.2):
    """Ask the chosen model for JSON that follows schema."""
    name = provider()
    if not name:
        raise NotReady("Choose an AI model first, in Settings.")
    return _ask(name, model(name), system, user, schema, max_tokens, temperature)


def _ask(name, chosen_model, system, user, schema, max_tokens, temperature):
    text = {"ollama": _ollama, "claude": _claude, "openai": _openai}[name](
        chosen_model, system, user, schema, max_tokens, temperature)
    data = json.loads(text)
    if not isinstance(data, dict) or any(field not in data for field in schema.get("required", [])):
        raise ValueError("The model's reply had missing parts.")
    return data


def _ollama(chosen_model, system, user, schema, max_tokens, temperature):
    try:
        response = requests.post(f"{OLLAMA_URL}/api/chat", timeout=420, json={
            "model": chosen_model, "stream": False, "think": False,
            # The schema also stops qwen3 from writing its reasoning into the reply.
            "format": schema,
            "options": {"temperature": temperature, "num_ctx": CONTEXT_TOKENS, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        response.raise_for_status()
    except requests.RequestException:
        raise NotReady("The local AI model did not answer. Check that Ollama is running, then try again.") from None
    data = response.json()
    if data.get("done_reason") == "length":
        raise ValueError("The model's reply was cut off.")
    return data["message"]["content"]


def strict(schema):
    """The same schema in the form Claude and ChatGPT accept: closed objects and no list lengths."""
    if isinstance(schema, list):
        return [strict(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {name: {key: strict(value) for key, value in part.items()} if name == "properties" else strict(part)
              for name, part in schema.items() if name not in ("minItems", "maxItems")}
    if result.get("type") == "object":
        result["additionalProperties"] = False
    return result


def _key(name):
    value = keys.get(PROVIDERS[name]["key"])
    if not value:
        raise NotReady(f"Add your {PROVIDERS[name]['name']} key in Settings.")
    return value


def _explain(sdk, error, company):
    """Turn an SDK error into a short reason. The error's own text is left out, because it can repeat the request."""
    if isinstance(error, (sdk.AuthenticationError, sdk.PermissionDeniedError)):
        return f"{company} did not accept this key."
    if isinstance(error, sdk.NotFoundError):
        return f"{company} does not offer this model to your key. Choose another one."
    if isinstance(error, sdk.RateLimitError):
        return f"{company} says the limit or credit of this key is used up. Try again later, or check its billing page."
    if isinstance(error, sdk.APIStatusError):
        billing = "credit" in str(error).lower() or "billing" in str(error).lower()
        return f"{company} says this key has no credit left." if billing else \
            f"{company} refused the request (error {error.status_code})."
    return f"{company} could not be reached. Check the internet connection."


# Both companies' newest models think before they answer and count that against the limit, so it gets extra room.
# They also refuse a temperature, so none is sent.
THINKING_ROOM = 6000


def _claude(chosen_model, system, user, schema, max_tokens, temperature):
    import anthropic  # loaded only when used, to save memory
    client = anthropic.Anthropic(api_key=_key("claude"), timeout=240)
    try:
        response = client.messages.create(
            model=chosen_model, max_tokens=max_tokens + THINKING_ROOM, system=system,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": strict(schema)}},
            messages=[{"role": "user", "content": user}])
    except anthropic.APIError as error:
        raise NotReady(_explain(anthropic, error, "Claude")) from None
    if response.stop_reason != "end_turn":
        raise ValueError(f"Claude gave no usable reply ({response.stop_reason}).")
    return "".join(block.text for block in response.content if block.type == "text")


def _openai(chosen_model, system, user, schema, max_tokens, temperature):
    import openai
    client = openai.OpenAI(api_key=_key("openai"), timeout=240)
    try:
        response = client.responses.create(
            model=chosen_model, max_output_tokens=max_tokens + THINKING_ROOM, store=False,
            input=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            text={"format": {"type": "json_schema", "name": "answer", "schema": strict(schema), "strict": True}})
    except openai.APIError as error:
        raise NotReady(_explain(openai, error, "OpenAI")) from None
    if response.status != "completed" or not response.output_text:
        raise ValueError("ChatGPT gave no usable reply.")
    return response.output_text
