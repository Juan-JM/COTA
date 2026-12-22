import json
import os
import re
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ProviderUnavailable(Exception):
    pass


class InvalidOutput(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(url, payload, headers=None, timeout=15):
    # The only callers use fixed loopback or Google HTTPS endpoints. Ignore proxy
    # environment variables and redirects to keep requests within those endpoints.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(
        url, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json", **(headers or {})}
    )
    with opener.open(request, timeout=timeout) as response:
        raw = response.read(256_001)
    if len(raw) > 256_000:
        raise InvalidOutput()
    return json.loads(raw)


def selection(provider, catalog):
    prompt = (
        "Order all numbered facts exactly once. Return only JSON with one field ids, "
        "an array of integers. Do not add, remove, or invent numbers. Facts: "
        + json.dumps(catalog, separators=(",", ":"))
    )
    try:
        if provider == "local":
            model = os.environ.get("COTA_LOCAL_TEXT_MODEL")
            if not model:
                raise ProviderUnavailable()
            result = post(
                "http://127.0.0.1:1234/v1/chat/completions",
                {
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0,
                    "stream": False,
                },
            )
            text = result["choices"][0]["message"]["content"]
        else:
            model = os.environ.get("COTA_GEMINI_MODEL", "")
            key = os.environ.get("COTA_GEMINI_API_KEY")
            if not key or not re.fullmatch(r"[A-Za-z0-9_.-]+", model):
                raise ProviderUnavailable()
            result = post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
                },
                {"x-goog-api-key": key},
            )
            text = result["candidates"][0]["content"]["parts"][0]["text"]
    except (OSError, TimeoutError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise ProviderUnavailable() from exc
    try:
        return json.loads(text)
    except (ValueError, TypeError) as exc:
        raise InvalidOutput() from exc
