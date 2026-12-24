"""Native Gemini function calling using the documented REST GenerateContent API."""
import httpx
from dataclasses import dataclass

@dataclass
class Decision:
    content: dict
    calls: list[dict]
    text: str
    usage: dict

class ModelUnavailable(Exception):
    pass

class Gemini:
    def __init__(self, api_key, model):
        self.api_key = api_key
        self.model = model

    async def decide(self, prompt, contents, tools):
        if not self.api_key:
            raise ModelUnavailable("Gemini API key is not configured.")
        body = {
            "systemInstruction": {"parts": [{"text": prompt}]},
            "contents": contents,
            "tools": [{"functionDeclarations": tools}],
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
        }
        try:
            async with httpx.AsyncClient(timeout=30, trust_env=False, follow_redirects=False) as http:
                response = await http.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                    headers={"x-goog-api-key": self.api_key},
                    json=body,
                )
                if response.status_code != 200:
                    raise ModelUnavailable(f"Gemini API returned HTTP {response.status_code}. Check model access, API key and quota.")
                raw = response.json()
        except (httpx.HTTPError, ValueError):
            raise ModelUnavailable("Gemini request failed. Check network and model configuration.") from None
        candidates = raw.get("candidates") or []
        if not candidates:
            raise ModelUnavailable("Gemini returned no usable response.")
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        # Keep entire returned model Content in the transient current-turn request
        # (including thoughtSignature fields required by newer Gemini models).
        # Never display, persist or log hidden thought parts.
        calls = [p["functionCall"] for p in parts if isinstance(p.get("functionCall"), dict)]
        text = "\n".join(p["text"] for p in parts if isinstance(p.get("text"), str) and not p.get("thought")).strip()
        if not calls and not text:
            raise ModelUnavailable("Gemini did not return a usable answer.")
        return Decision(content, calls, text, raw.get("usageMetadata") or {})

def response_parts(calls, results):
    parts = []
    for call, result in zip(calls, results, strict=True):
        fr = {"name": call.get("name", ""), "response": result}
        if isinstance(call.get("id"), str):
            fr["id"] = call["id"]
        parts.append({"functionResponse": fr})
    return {"role": "user", "parts": parts}
