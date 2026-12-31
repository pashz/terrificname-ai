"""The demo's server with a stand-in for Claude. Nothing is sent anywhere.  python -m pytest -q"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import anthropic
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server

SECRET = "sk-ant-not-a-real-key"
NAME = next(iter(server.NAMES))


class Claude:
    def __init__(self, *picks, fail=None):
        self.asked, self.picks, self.fail = [], picks, fail
        self.messages = SimpleNamespace(parse=self.parse)

    async def parse(self, **k):
        self.asked.append(k)
        if self.fail:
            raise self.fail
        return SimpleNamespace(parsed_output=server.Picks(picks=[server.Pick(name=n, reason="It *fits* well.") for n in self.picks]))


@pytest.fixture
def web():
    server.app.state.limits = server.Limits(3, 5)
    server.app.state.claude = Claude(NAME, "invented-name.com")
    return TestClient(server.app)


def ask(web, text="a bakery for dogs", who="1.1.1.1"):
    return web.post("/chat", json={"text": text}, headers={"x-forwarded-for": who})


def test_only_names_of_the_list_are_spoken(web):
    r = ask(web).json()
    assert r == {"response": f"My first pick is {NAME}. It fits well.", "names": [NAME]}


def test_there_are_only_three_addresses(web):
    for path in ("/conversation-token", "/debug/models", "/docs", "/openapi.json", "/redoc", "/domains/search?q=a"):
        assert web.get(path).status_code == 404, path
    with pytest.raises(Exception):
        with web.websocket_connect("/speech-engine"):
            pass


def test_no_key_and_no_voice_service_in_any_answer(web, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    server.app.state.claude = Claude(fail=anthropic.APIConnectionError(message=SECRET, request=None))
    pages = [web.get("/").text, web.get("/health").text, ask(web).text]
    assert not any(SECRET in p or "elevenlabs" in p.lower() for p in pages)
    assert ask(web).status_code == 502


def test_one_visitor_and_the_whole_day_have_a_limit(web):
    assert [ask(web).status_code for _ in range(4)] == [200, 200, 200, 429]
    assert [ask(web, who=f"2.2.2.{i}").status_code for i in range(3)] == [200, 200, 429]
    assert len(server.app.state.claude.asked) == 5


def test_a_made_up_first_address_does_not_help(web):
    assert [ask(web, who=f"9.9.9.{i}, 1.1.1.1").status_code for i in range(4)] == [200, 200, 200, 429]


def test_limits_run_out_with_time():
    x = server.Limits(1, 2)
    assert [x.refuse("a", 0) is None, x.refuse("a", 10) is None, x.refuse("a", 3_700) is None, x.refuse("b", 3_800) is None, x.refuse("b", 90_200) is None] == [True, False, True, False, True]


@pytest.mark.parametrize("body, status", [("{}", 422), ('{"text": "ab"}', 422), (json.dumps({"text": "x" * 401}), 422), ("not json", 422), ('{"text": "      "}', 422), ('{"text": "\\u0000\\u0000\\u0000"}', 422), ('{"text": "\\u200b\\u200b\\u200b"}', 422), (json.dumps({"text": "x" * 5000}), 413),
                                          ('{"messages": [{"role": "user", "content": "hi there"}]}', 422)])
def test_long_or_odd_bodies_never_reach_the_model(web, body, status):
    assert web.post("/chat", content=body, headers={"content-type": "application/json"}).status_code == status
    assert server.app.state.claude.asked == []


def test_a_form_on_another_site_is_refused(web):
    assert web.post("/chat", content='{"text": "a bakery"}', headers={"content-type": "text/plain"}).status_code == 415
    for kind in ("text/plain; application/json", "text/plain;application/json", "multipart/form-data; boundary=application/json", ""):
        assert web.post("/chat", content='{"text": "a bakery"}', headers={"content-type": kind}).status_code == 415, kind
    for site, status in (("cross-site", 403), ("same-site", 403), ("same-origin", 200)):
        assert web.post("/chat", json={"text": "a bakery"}, headers={"sec-fetch-site": site}).status_code == status
    assert len(server.app.state.claude.asked) == 1
    r = web.options("/chat", headers={"origin": "https://evil.example", "access-control-request-method": "POST", "access-control-request-headers": "content-type"})
    assert "access-control-allow-origin" not in r.headers


def test_a_slow_sender_is_let_go(web, monkeypatch):
    async def never(request):
        await server.asyncio.sleep(5)
    monkeypatch.setattr(server, "SLOW", 0.05)
    monkeypatch.setattr(server, "read_body", never)
    assert ask(web).status_code == 408


def test_a_long_reason_is_cut():
    said, _ = server.speak([server.Pick(name=NAME, reason="x" * 5000)])
    assert len(said) < 400


def test_without_a_key_the_demo_says_so(web):
    server.app.state.claude = None
    assert ask(web).status_code == 503
    assert web.get("/health").json() == {"status": "ok", "names": len(server.NAMES), "model_key": False}


def test_nothing_is_offered_for_sale():
    page = (ROOT / "static" / "index.html").read_text(encoding="utf-8").lower()
    assert "not for sale" in page and "not for sale" in server.PROMPT
    assert "available for acquisition" not in page + server.PROMPT.lower()
