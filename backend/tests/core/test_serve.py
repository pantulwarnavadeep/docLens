"""The local API: token, Host and origin checks, routing, and the JSON shapes."""

import threading

import httpx
import pytest
from test_answer import SOURCES

from doclens.core.answer.engine import Answer
from doclens.core.guide.plan import Guide, GuideStep
from doclens.core.llm.router import AllModelsFailed, Attempt
from doclens.core.serve.api import build_api, no_model_message
from doclens.core.serve.http import load_or_create_token, make_server, origin_allowed

TOKEN = "t" * 43
EXT = "chrome-extension://abcdefghijklmnop"
SEEN = []
"""The pages the guide was asked with."""


def fake_answer(app, question):
    if question == "boom":
        raise RuntimeError("secret internals gsk_should_not_leak")
    if question == "no quota":
        attempt = Attempt("m", "rate limited: HTTP 429 in organization org_private")
        raise AllModelsFailed([attempt], quota_spent=True, retry_in=334.8)
    return Answer(question, "answered", "Press **S** [1].", SOURCES, [1], model="fake", tries=1)


def fake_guide(app, question, page):
    SEEN.append(page)
    step = GuideStep("Press **S** [1].", [1], ui_id="btnSplit", selector="#btnSplit")
    return Guide(question, "answered", "Press **S** [1].", SOURCES, [1], steps=[step])


@pytest.fixture
def server():
    api = build_api({"fablecut"}, fake_answer, fake_guide, {"models": ["fake"]})
    httpd = make_server(api, TOKEN, 0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def auth(**extra):
    return {"Authorization": f"Bearer {TOKEN}", **extra}


def test_token_is_required(server):
    assert httpx.get(f"{server}/v1/health").status_code == 401
    wrong = httpx.get(f"{server}/v1/health", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401 and wrong.json() == {"error": "missing or wrong token"}
    ok = httpx.get(f"{server}/v1/health", headers=auth())
    assert ok.status_code == 200
    assert ok.json() == {"ok": True, "api": 1, "apps": ["fablecut"], "models": ["fake"]}
    assert ok.headers["cache-control"] == "no-store"


def test_foreign_host_header_is_refused(server):
    reply = httpx.get(f"{server}/v1/health", headers=auth(Host="evil.example:80"))
    assert reply.status_code == 403


def test_web_pages_are_refused_and_extensions_allowed(server):
    web = httpx.get(f"{server}/v1/health", headers=auth(Origin="https://evil.example"))
    assert web.status_code == 403 and "access-control-allow-origin" not in web.headers
    ext = httpx.get(f"{server}/v1/health", headers=auth(Origin=EXT))
    assert ext.status_code == 200 and ext.headers["access-control-allow-origin"] == EXT


def test_preflight(server):
    ok = httpx.options(f"{server}/v1/guide", headers={"Origin": EXT})
    assert ok.status_code == 204
    assert "Authorization" in ok.headers["access-control-allow-headers"]
    assert httpx.options(f"{server}/v1/guide", headers={"Origin": "http://x"}).status_code == 403


def test_guide_and_answer_replies(server):
    guide = httpx.post(
        f"{server}/v1/guide", headers=auth(), json={"app": "fablecut", "question": " split? "}
    ).json()
    assert guide["question"] == "split?" and guide["status"] == "answered"
    assert guide["steps"][0]["ui_id"] == "btnSplit" and guide["steps"][0]["selector"] == "#btnSplit"
    assert guide["sources"][0] == {
        "n": 1,
        "title": "Keyboard shortcuts > Editing",
        "url": "https://example.test/1",
        "audience": "user",
        "cited": True,
    }
    assert "text" not in guide["sources"][0]  # doc text is not sent back
    answer = httpx.post(
        f"{server}/v1/answer", headers=auth(), json={"app": "fablecut", "question": "q"}
    ).json()
    assert answer["grounded"] is True and "steps" not in answer


def test_the_page_reaches_the_guide_and_nothing_else_does(server):
    control = {"key": "a1", "role": "button", "name": "Split"}
    body = {"app": "fablecut", "question": "q", "page": {"version": "1", "controls": [control]}}
    assert httpx.post(f"{server}/v1/guide", headers=auth(), json=body).status_code == 200
    assert SEEN[-1].open == {"a1"} and SEEN[-1].share is False
    control["value"] = "what the user typed"
    reply = httpx.post(f"{server}/v1/guide", headers=auth(), json=body)
    assert reply.status_code == 400 and "typed" not in reply.text
    del control["value"]
    assert httpx.post(f"{server}/v1/answer", headers=auth(), json=body).status_code == 400


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"app": "photoshop", "question": "q"}, 400),
        ({"app": "fablecut"}, 400),
        ({"app": "fablecut", "question": ""}, 400),
        ({"app": "fablecut", "question": "q", "project": "x"}, 400),
    ],
)
def test_bad_bodies(server, body, status):
    reply = httpx.post(f"{server}/v1/guide", headers=auth(), json=body)
    assert reply.status_code == status and "error" in reply.json()


def test_not_json_and_too_large(server):
    bad = httpx.post(f"{server}/v1/guide", headers=auth(), content=b"not json")
    assert bad.status_code == 400
    big = httpx.post(f"{server}/v1/guide", headers=auth(), content=b"x" * (257 * 1024))
    assert big.status_code == 413


def test_routing_errors(server):
    assert httpx.get(f"{server}/v1/guide", headers=auth()).status_code == 405
    assert httpx.get(f"{server}/v1/nothing", headers=auth()).status_code == 404


def test_internal_errors_do_not_leak(server):
    reply = httpx.post(
        f"{server}/v1/answer", headers=auth(), json={"app": "fablecut", "question": "boom"}
    )
    assert reply.status_code == 500 and reply.json() == {"error": "internal error"}
    assert "gsk_" not in reply.text


def test_spent_quota_says_when_to_try_again(server):
    reply = httpx.post(
        f"{server}/v1/answer", headers=auth(), json={"app": "fablecut", "question": "no quota"}
    )
    assert reply.status_code == 503
    assert reply.json() == {
        "error": "The free AI quota is used up for now. Try again in about 6 minutes."
    }


def test_no_model_messages():
    assert "Try again later" in no_model_message(AllModelsFailed([], quota_spent=True))
    one = no_model_message(AllModelsFailed([], quota_spent=True, retry_in=5))
    assert one.endswith("in about 1 minute.")
    assert "busy" in no_model_message(AllModelsFailed([], transient=True))
    assert "doclens serve" in no_model_message(AllModelsFailed([]))


def test_origin_rules():
    assert origin_allowed(None, [])
    assert origin_allowed(EXT, [])
    assert not origin_allowed("chrome-extension://", [])
    assert not origin_allowed("http://localhost:7777", [])
    assert origin_allowed(EXT, [EXT]) and not origin_allowed("chrome-extension://other", [EXT])


def test_token_file_is_made_once(tmp_path):
    path = tmp_path / "sub" / "serve-token"
    first = load_or_create_token(path)
    assert len(first) >= 32 and load_or_create_token(path) == first
    path.write_text("short\n", encoding="utf-8")
    assert load_or_create_token(path) != "short"
