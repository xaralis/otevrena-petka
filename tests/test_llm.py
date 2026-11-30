"""The API adapter's fallback for a schema too large for structured outputs."""

from types import SimpleNamespace

import anthropic
import httpx
import pytest

from petka import llm

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"],
          "additionalProperties": False}


def _msg(text):
    return SimpleNamespace(stop_reason="end_turn", stop_details=None, model="m",
                           content=[SimpleNamespace(type="text", text=text)],
                           usage=SimpleNamespace(input_tokens=1, cache_read_input_tokens=0, output_tokens=1))


def _bad_request(message):
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    return anthropic.BadRequestError(message, response=httpx.Response(400, request=req), body=None)


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(self, client, system, content, effort, max_tokens, model, fmt):
        seen.append({"system": system, "fmt": fmt})
        if fmt:
            raise _bad_request("The compiled grammar is too large, which would cause performance "
                               "issues. Simplify your tool schemas or reduce the number of strict tools.")
        return _msg(seen_answer[0])

    seen_answer = ['Tady je výsledek:\n```json\n{"n": 3}\n```']
    monkeypatch.setattr(llm.AnthropicAPI, "_stream", fake)
    monkeypatch.setattr(anthropic, "Anthropic", lambda: None)
    return seen, seen_answer


def test_too_large_schema_goes_as_text_and_is_validated(calls):
    seen, _ = calls
    assert llm.AnthropicAPI().structured("sys", "text", SCHEMA) == {"n": 3}
    assert seen[0]["fmt"] and seen[1]["fmt"] is None
    assert '"required": ["n"]' in seen[1]["system"]


def test_fallback_answer_not_matching_the_schema_fails(calls):
    _, answer = calls
    answer[0] = '{"n": "tři"}'
    with pytest.raises(llm.LLMError, match="does not match the schema"):
        llm.AnthropicAPI().structured("sys", "text", SCHEMA)


def test_other_bad_requests_are_not_retried(monkeypatch):
    def fake(self, *a):
        raise _bad_request("max_tokens: too big")
    monkeypatch.setattr(llm.AnthropicAPI, "_stream", fake)
    monkeypatch.setattr(anthropic, "Anthropic", lambda: None)
    with pytest.raises(anthropic.BadRequestError):
        llm.AnthropicAPI().structured("sys", "text", SCHEMA)


def test_extract_json():
    assert llm.extract_json('{"a": 1}') == {"a": 1}
    assert llm.extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert llm.extract_json('Výsledek: {"a": {"b": 2}} hotovo') == {"a": {"b": 2}}
    with pytest.raises(llm.LLMError):
        llm.extract_json("nic")
