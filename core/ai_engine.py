"""
Hybrid AI EQ engine.

Python (librosa/numpy) does the FFT math; an LLM reasons over the peak
summary and returns a structured EQ curve.

Supported providers
-------------------
  ollama  – local, offline (requires Ollama running on localhost)
  claude  – Anthropic API
  gemini  – Google Generative AI API
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from core.dsp_engine import EQNode

# ---------------------------------------------------------------------------
# Prompt loading — edit prompts.json in the project root to tune behaviour
# ---------------------------------------------------------------------------

_PROMPTS_FILE = Path(__file__).parent.parent / "prompts.json"


def _load_prompts() -> tuple[str, str]:
    """Load system prompt and user template from prompts.json."""
    with open(_PROMPTS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return data["system"], data["user_template"]


# Module-level cache — reloaded each call so edits take effect without restart
def _system_prompt() -> str:
    return _load_prompts()[0]


def _user_prompt(game_name: str, peak_summary: str) -> str:
    template = _load_prompts()[1]
    return template.format(game_name=game_name, peak_summary=peak_summary)


# Expose for the debug dialog (reads current file contents)
def get_system_prompt() -> str:
    return _system_prompt()


SYSTEM_PROMPT = _system_prompt()  # backwards-compat for debug dialog import


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _parse_nodes(text: str) -> list[EQNode]:
    """Parse LLM response text → list[EQNode]. Raises ValueError on invalid data."""
    import re

    # Extract the first [...] block from the response — handles prose wrappers,
    # markdown fences, and models that add explanations around the JSON.
    match = re.search(r"\[.*?\]", text, re.DOTALL)
    if match:
        text = match.group(0)
    else:
        # Fallback: strip markdown fences and try the whole text
        text = re.sub(r"```[a-z]*", "", text).strip()

    raw = json.loads(text)

    # Models often return a dict instead of an array — normalise it.
    if isinstance(raw, dict):
        # Single node returned directly e.g. {"type": "Peak", "frequency": 150, ...}
        if "frequency" in raw:
            raw = [raw]
        else:
            # Array wrapped in a dict e.g. {"nodes": [...]}
            for key in ("nodes", "filters", "eq", "eq_nodes", "eq_filters", "equalizer"):
                if isinstance(raw.get(key), list):
                    raw = raw[key]
                    break
            else:
                for val in raw.values():
                    if isinstance(val, list):
                        raw = val
                        break

    if not isinstance(raw, list):
        raise ValueError(f"Expected JSON array, got {type(raw).__name__}. Full response: {text[:500]}")

    nodes: list[EQNode] = []
    for item in raw:
        ftype = str(item.get("type", "peak")).lower()
        freq = float(item["frequency"])
        gain = float(item.get("gain", 0.0))
        q = float(item.get("q_factor", 1.4))
        nodes.append(EQNode(freq=freq, gain_db=gain, q=q, filter_type=ftype))
    return nodes


def _extract_eq_suggestion(text: str) -> list[EQNode] | None:
    """
    Look for an EQ_SUGGESTION block in the LLM reply.
    Returns parsed nodes if found, None otherwise.
    """
    import re
    match = re.search(r"EQ_SUGGESTION:\s*(\[.*?\])", text, re.DOTALL)
    if not match:
        return None
    try:
        return _parse_nodes(match.group(1))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Provider enum (plain strings so they survive QSettings serialisation)
# ---------------------------------------------------------------------------

class AIProvider:
    OLLAMA = "ollama"
    CLAUDE = "claude"
    GEMINI = "gemini"


# ---------------------------------------------------------------------------
# Main engine class
# ---------------------------------------------------------------------------

class AIEngine:
    def __init__(
        self,
        provider: str,
        model: str,
        api_key: str = "",
        ollama_base_url: str = "http://localhost:11434",
    ) -> None:
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.ollama_base_url = ollama_base_url
        # Populated after each call — inspect for debugging
        self.last_user_prompt: str = ""
        self.last_raw_response: str = ""

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def get_eq_nodes(self, game_name: str, peak_summary: str) -> list[EQNode]:
        """Send peak data to the configured LLM and return EQ nodes."""
        self.last_user_prompt = _user_prompt(game_name, peak_summary)
        self.last_raw_response = ""
        if self.provider == AIProvider.OLLAMA:
            return self._call_ollama(self.last_user_prompt)
        if self.provider == AIProvider.CLAUDE:
            return self._call_claude(self.last_user_prompt)
        if self.provider == AIProvider.GEMINI:
            return self._call_gemini(self.last_user_prompt)
        raise ValueError(f"Unknown provider: {self.provider!r}")

    # ------------------------------------------------------------------
    # Provider implementations
    # ------------------------------------------------------------------

    def _call_ollama(self, user_prompt: str) -> list[EQNode]:
        import json as _json
        import urllib.request

        # Do NOT pass format="json" — small models interpret that as
        # "return a single JSON object" and ignore array instructions.
        payload = _json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }).encode()

        url = self.ollama_base_url.rstrip("/") + "/api/chat"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = _json.loads(resp.read())

        self.last_raw_response = data["message"]["content"]
        return _parse_nodes(self.last_raw_response)

    def _call_claude(self, user_prompt: str) -> list[EQNode]:
        from anthropic import Anthropic  # type: ignore[import]

        key = self.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        client = Anthropic(api_key=key)
        message = client.messages.create(
            model=self.model,
            max_tokens=512,
            temperature=0.2,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_prompt}],
        )
        self.last_raw_response = message.content[0].text
        return _parse_nodes(self.last_raw_response)

    def _call_gemini(self, user_prompt: str) -> list[EQNode]:
        from google import genai  # type: ignore[import]
        from google.genai import types  # type: ignore[import]

        key = self.api_key or os.environ.get("GEMINI_API_KEY", "")
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        self.last_raw_response = response.text
        return _parse_nodes(self.last_raw_response)

    # ------------------------------------------------------------------
    # Chat
    # ------------------------------------------------------------------

    def send_chat_message(
        self,
        messages: list[dict],
        system_prompt: str,
    ) -> tuple[str, list[EQNode] | None]:
        """
        Send a multi-turn conversation to the LLM and return (reply_text, nodes_or_None).

        `messages` is a list of {"role": "user"|"assistant", "content": str}.
        The system prompt is passed separately.

        If the reply contains an EQ_SUGGESTION block, the nodes are parsed and
        returned as the second element; otherwise None is returned.
        """
        if self.provider == AIProvider.OLLAMA:
            reply = self._chat_ollama(messages, system_prompt)
        elif self.provider == AIProvider.CLAUDE:
            reply = self._chat_claude(messages, system_prompt)
        elif self.provider == AIProvider.GEMINI:
            reply = self._chat_gemini(messages, system_prompt)
        else:
            raise ValueError(f"Unknown provider: {self.provider!r}")

        nodes = _extract_eq_suggestion(reply)
        return reply, nodes

    def _chat_ollama(self, messages: list[dict], system_prompt: str) -> str:
        import json as _json
        import urllib.request

        payload = _json.dumps({
            "model": self.model,
            "messages": [{"role": "system", "content": system_prompt}] + messages,
            "stream": False,
        }).encode()
        url = self.ollama_base_url.rstrip("/") + "/api/chat"
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = _json.loads(resp.read())
        return data["message"]["content"]

    def _chat_claude(self, messages: list[dict], system_prompt: str) -> str:
        from anthropic import Anthropic  # type: ignore[import]

        key = self.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        client = Anthropic(api_key=key)
        message = client.messages.create(
            model=self.model,
            max_tokens=1024,
            temperature=0.5,
            system=system_prompt,
            messages=messages,
        )
        return message.content[0].text

    def _chat_gemini(self, messages: list[dict], system_prompt: str) -> str:
        from google import genai  # type: ignore[import]
        from google.genai import types  # type: ignore[import]

        key = self.api_key or os.environ.get("GEMINI_API_KEY", "")
        client = genai.Client(api_key=key)
        # Gemini uses "contents" list; convert role "assistant" → "model"
        contents = [
            {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
            for m in messages
        ]
        response = client.models.generate_content(
            model=self.model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.5,
            ),
        )
        return response.text

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    @staticmethod
    def list_ollama_models(base_url: str = "http://localhost:11434") -> list[str]:
        """Return names of locally installed Ollama models.

        Uses the Ollama REST API directly (GET /api/tags) so it works
        regardless of which version of the ollama Python SDK is installed,
        and avoids the Windows localhost→IPv6 resolution issue.

        Raises on failure so callers can show the real error to the user.
        """
        import json as _json
        import urllib.request

        url = base_url.rstrip("/") + "/api/tags"
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = _json.loads(resp.read())

        names: list[str] = []
        for m in data.get("models", []):
            name = m.get("model") or m.get("name", "")
            if name:
                names.append(name)
        return names
