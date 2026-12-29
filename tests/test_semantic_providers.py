"""Provider boundaries use test vectors and reserved hosts. No paid calls or model runs."""

import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "atlas" / "full_web"
ORIGIN = "https://viewer.example"
SERVICE = "https://reader.example/v1/embeddings"
TOKEN = "atlas_" + "a" * 43
MODEL = "text-embedding-3-large"
QUERY = "How do models recall facts?"


def embedding(model=MODEL, dims=3072):
    return {"model": model, "data": [{"embedding": [3, 4] + [0] * (dims - 2)}]}


def test_service_is_private_restricted_and_does_not_repeat_requests(capsys):
    spec = importlib.util.spec_from_file_location("reader", ROOT / "scripts" / "atlas_embedding_service.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    calls = []

    def upstream(request):
        assert str(request.url) == "https://api.openai.com/v1/embeddings"
        assert request.headers["authorization"] == "Bearer test-only"
        calls.append(json.loads(request.content))
        if len(calls) == 1:
            return httpx.Response(200, json=embedding())
        return httpx.Response(429, json={"error": {"message": "sensitive-provider-detail"}})

    with httpx.Client(transport=httpx.MockTransport(upstream)) as client:
        with reader.create_server(0, {ORIGIN}, TOKEN, "test-only", client) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/v1/embeddings"
                headers = {"origin": ORIGIN, "authorization": "Bearer " + TOKEN}
                body = {"input": QUERY, "model": MODEL, "dimensions": 3072, "encoding_format": "float"}
                with httpx.Client(trust_env=False) as local:
                    check = local.options(url, headers={"origin": ORIGIN})
                    assert check.status_code == 204
                    assert check.headers["access-control-allow-origin"] == ORIGIN
                    assert local.post(url, json=body, headers={"origin": ORIGIN}).status_code == 401
                    denied = local.post(url, json=body, headers={**headers, "origin": "https://other.example"})
                    assert denied.status_code == 403 and "access-control-allow-origin" not in denied.headers
                    assert local.post(url + "?query=x", json=body, headers=headers).status_code == 404
                    for invalid in [{"input": []}, {"input": " "}, {"model": "other"}, {"dimensions": 1},
                                    {"input": "a" * 40_000}, {"extra": 1}]:
                        assert local.post(url, json={**body, **invalid}, headers=headers).is_client_error
                    assert not calls
                    assert local.post(url, json=body, headers=headers).json() == embedding()
                    failed = local.post(url, json=body, headers=headers)
                    assert failed.status_code == 429 and "sensitive-provider-detail" not in failed.text
                    assert calls == [body, body]
            finally:
                server.shutdown()
                worker.join()
    logs = capsys.readouterr()
    assert not any(s in logs.out + logs.err for s in (TOKEN, "test-only", QUERY, "sensitive-provider-detail"))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        yield chromium
        chromium.close()


@pytest.fixture
def viewer(browser):
    """Intercept all traffic, including sign-in and the worker's local-only mock runtime."""
    context = browser.new_context()
    page = context.new_page()
    events = []
    responses = []
    page.set_default_timeout(4500)

    def reply(route):
        url = route.request.url
        if url == ORIGIN + "/":
            return route.fulfill(content_type="text/html", body="<div id='settings'></div>")
        if url in (ORIGIN + "/" + s for s in ("semantic-providers.js", "semantic-connect.js", "semantic-callback.html")):
            return route.fulfill(path=WEB / url.split("/")[-1])
        if url.startswith(ORIGIN + "/semantic-callback.html?"):
            return route.fulfill(path=WEB / "semantic-callback.html")
        if url == ORIGIN + "/local/transformers.min.js":
            return route.fulfill(content_type="text/javascript", body=MOCK_RUNTIME)
        if url == "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.4.0/dist/transformers.min.js":
            events.append(("runtime", url))
            return route.fulfill(content_type="text/javascript", headers={"Access-Control-Allow-Origin": ORIGIN},
                                 body=MOCK_RUNTIME)
        if url.startswith("https://openrouter.ai/auth?"):
            return route.fulfill(content_type="text/html", body="<title>Mock consent</title>")
        if url in (SERVICE, "https://openrouter.ai/api/v1/auth/keys", "https://openrouter.ai/api/v1/embeddings"):
            cors = {"Access-Control-Allow-Origin": ORIGIN, "Access-Control-Allow-Headers": "authorization,content-type"}
            if route.request.method == "OPTIONS":
                return route.fulfill(status=204, headers=cors)
            events.append((url, route.request.post_data_json, route.request.headers.get("authorization")))
            status, data = responses.pop(0)
            if status is None:
                return route.abort()
            return route.fulfill(status=status, headers=cors, json=data)
        events.append(("unexpected", url))
        route.abort()

    context.route("**/*", reply)
    page.goto(ORIGIN)
    page.evaluate("""async () => {
        window.providers = await import('./semantic-providers.js');
        providers.setupConnection(document.getElementById('settings'));
        window.run = async args => {
            try {
                const v = await providers.embed({model:'openai',query:'How do models recall facts?',...args});
                return [v.length,v[0],v[1]];
            } catch (e) {return e.message}
        }
    }""")
    try:
        yield page, events, responses
    finally:
        context.close()


MOCK_RUNTIME = """
export const env = {backends:{onnx:{wasm:{}}}};
export async function pipeline(task,id,opts) {
    const remote = import.meta.url.startsWith('https://cdn.');
    if (task !== 'feature-extraction' || opts.dtype !== 'q8' || env.allowRemoteModels !== remote ||
        env.allowLocalModels === remote || (!remote && env.localModelPath !== '/local/models/') ||
        !/^[a-f0-9]{40}$/.test(opts.revision)) throw Error('Wrong options');
    opts.progress_callback({status:"progress",progress:95,file:"model_quantized.onnx"});
    const english = id==='Xenova/bge-small-en-v1.5';
    const run = async (input, config) => {
        const prefix = english?'Represent this sentence for searching relevant passages: ':'query: ';
        if (input!==prefix+'hello' || config.pooling!==(english?'cls':'mean')) throw Error('Wrong preprocessing');
        const data = new Float32Array(384);
        data.set([3,4]);
        return {data};
    };
    run.tokenizer = text => ({input_ids:{dims:[1,text.length]}});
    return run;
}
"""


def test_local_runtime_no_network_and_separate_models(viewer):
    page, events, _ = viewer
    for model in ["english", "multilingual", "english"]:
        result = page.evaluate("o=>run(o)", {"model": model, "query": "hello", "local": "/local/"})
        assert result == pytest.approx([384, .6, .8])
    assert "model" in page.evaluate("run({model:'unknown'})").lower()
    assert not events


def test_public_runtime_on_demand_and_overlong_query(viewer):
    page, events, _ = viewer
    assert not events
    assert isinstance(page.evaluate("run({model:'english',local:'https://other.example/files'})"), str)
    assert not events
    result = page.evaluate("""() => {
        window.progress = [];
        return run({model:'english', query:'hello', onProgress:s=>progress.push(s)});
    }""")
    assert result == pytest.approx([384, .6, .8])
    assert "95%" in page.evaluate("progress.join(' ')")
    assert "512" in page.evaluate("run({model:'english', query:'a'.repeat(520)})")
    assert len(events) == 1 and events[0][0] == "runtime"


def pair(page):
    page.locator("[data-route]").select_option("service")
    page.locator("[data-endpoint]").fill(SERVICE)
    page.locator("[data-token]").fill(TOKEN)
    page.locator("[data-connect]").click()
    expect(page.locator("[data-consent]")).to_be_visible()


def test_paid_consent_cache_cancellation_and_no_hidden_retry(viewer):
    page, events, responses = viewer
    page.evaluate("""() => {
        window.authorized = [];
        document.querySelector("#settings").addEventListener("connectionchange", e=>authorized.push(e.detail.authorized));
    }""")
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    pair(page)
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    page.locator("[data-consent]").check()
    assert isinstance(page.evaluate("run({explicit:false})"), str)
    assert isinstance(page.evaluate("run({signal:AbortSignal.abort(),explicit:true})"), str)
    assert not events
    responses.extend([(200, embedding()), (429, {"message": "private error"})])
    assert page.evaluate("run({explicit:true})") == pytest.approx([3072, .6, .8])
    assert page.evaluate("run({explicit:false})") == pytest.approx([3072, .6, .8])
    assert len(events) == 1 and events[0][0] == SERVICE and events[0][2] == "Bearer " + TOKEN
    assert events[0][1]["input"] == QUERY
    result = page.evaluate("run({query:'different',explicit:true})")
    assert "private error" not in result and len(events) == 2
    page.locator("[data-disconnect]").click()
    assert page.evaluate("authorized") == [False, True, False]
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    assert len(events) == 2
    assert TOKEN not in page.content() + page.evaluate("JSON.stringify([localStorage,sessionStorage])")


def test_reject_invalid_vectors_and_unsafe_endpoints(viewer):
    page, events, responses = viewer
    page.locator("[data-route]").select_option("service")
    for endpoint in ["http://reader.example/v1/embeddings", SERVICE + "?token=bad", "https://user@reader.example"]:
        page.locator("[data-endpoint]").fill(endpoint)
        page.locator("[data-token]").fill(TOKEN)
        page.locator("[data-connect]").click()
        expect(page.locator("[data-consent]")).to_be_hidden()
    assert not events
    pair(page)
    page.locator("[data-consent]").check()
    for body in [embedding("other"), embedding(dims=384), {"model": MODEL,"data":[{"embedding":[0]*3072}]},
                 {"model": MODEL, "data":[{"embedding":[None]*3072}]}]:
        responses.append((200, body))
        assert isinstance(page.evaluate("run({explicit:true})"), str)
    assert len(events) == 4


def test_consent_revocation_connection_errors_and_no_automatic_fallback(viewer):
    page, events, responses = viewer
    pair(page)
    page.locator("[data-consent]").check()
    for status, hint in [(401, "revoked"), (402, "credits"), (403, "denied"), (None, "processed")]:
        responses.append((status, {}))
        assert hint in page.evaluate("run({explicit:true})")
    responses.append((200, embedding()))
    assert page.evaluate("run({explicit:true})") == pytest.approx([3072, .6, .8])
    page.locator("[data-consent]").uncheck()
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    page.locator("[data-consent]").check()
    assert isinstance(page.evaluate("run({explicit:false})"), str)
    page.locator("[data-route]").select_option("router")
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    assert len(events) == 5 and all(event[0] == SERVICE for event in events)


def test_router_callback_uses_state_pkce_and_ephemeral_access(viewer):
    page, events, responses = viewer
    with page.context.expect_page() as pending:
        page.locator("[data-connect]").click()
    popup = pending.value
    popup.wait_for_url("https://openrouter.ai/auth?**", timeout=4500)
    auth = parse_qs(urlsplit(popup.url).query)
    state = auth["state"][0]
    assert auth["code_challenge_method"] == ["S256"]
    assert len(auth["code_challenge"][0]) == 43
    assert auth["expiration"] == ["1-hour"] and auth["limit"] == ["0.10"]
    assert popup.evaluate("window.opener===null")
    responses.extend([(200, {"key":"test-access"}), (200, embedding("openai/" + MODEL))])
    with popup.expect_event("close", timeout=4500):
        popup.goto(auth["callback_url"][0] + "?state=" + state + "&code=test-code", wait_until="commit")
    expect(page.locator("[data-consent]")).to_be_visible()
    assert len(events) == 1
    assert events[0][1]["code"] == "test-code"
    assert len(events[0][1]["code_verifier"]) == 43
    assert events[0][1]["code_verifier"] not in popup.url
    digest = hashlib.sha256(events[0][1]["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == auth["code_challenge"][0]
    page.locator("[data-consent]").check()
    assert page.evaluate("run({explicit:true})") == pytest.approx([3072,.6,.8])
    assert events[-1][1]["model"] == "openai/" + MODEL
    assert events[-1][2] == "Bearer test-access"
    assert "test-access" not in page.content() + page.evaluate("JSON.stringify([localStorage,sessionStorage])")


def test_router_denial_or_wrong_state_is_not_a_connection(viewer):
    page, events, _ = viewer
    with page.context.expect_page() as pending:
        page.locator("[data-connect]").click()
    popup = pending.value
    popup.wait_for_url("https://openrouter.ai/auth?**", timeout=4500)
    auth = parse_qs(urlsplit(popup.url).query)
    popup.goto(auth["callback_url"][0] + "?state=incorrect&code=wrong", wait_until="commit")
    page.locator("[data-disconnect]").click()
    expect(page.locator("[data-consent]")).to_be_hidden()
    assert isinstance(page.evaluate("run({explicit:true})"), str)
    assert not events


def test_runtime_pins_and_atomic_cache_install(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("runtime", ROOT / "scripts" / "semantic_runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    javascript = (WEB / "semantic-providers.js").read_text(encoding="utf-8")
    releases = list(runtime.files("all"))
    assert len(releases) == 11
    for url, path, digest in releases:
        assert len(bytes.fromhex(digest)) == 32
        if path.startswith("models/"):
            assert url.split("/resolve/")[1].split("/")[0] in javascript
    calls = []

    def upstream(request):
        calls.append(request)
        return httpx.Response(200, content=b"mock asset")

    digest = hashlib.sha256(b"mock asset").hexdigest()
    cache, target = tmp_path / "cache", tmp_path / "site"
    with httpx.Client(transport=httpx.MockTransport(upstream)) as client:
        def install(sha):
            runtime.install(client, "https://cdn.example/runtime.js", "runtime.js", sha, target, cache)

        install(digest)
        assert (target / "runtime.js").read_bytes() == b"mock asset"
        (target / "runtime.js").write_bytes(b"damaged")
        install(digest)
        assert len(calls) == 1 and (target / "runtime.js").read_bytes() == b"mock asset"
        with pytest.raises(ValueError, match="SHA-256"):
            install("0" * 64)
        assert (target / "runtime.js").read_bytes() == b"mock asset"
    monkeypatch.setattr(runtime, "files", lambda model: [("", "runtime.js" if model == "english" else "other", digest)])
    runtime.write_status(target)
    assert json.loads((target / "installed.json").read_text()) == {"english": True, "multilingual": False}


def test_query_parity_fixture_preserves_order_and_restricts_server(monkeypatch, tmp_path):
    """Prove parity measurement on orthogonal synthetic vectors without loading a model."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import check_semantic_queries as check
    import numpy as np

    sample = np.eye(2, 384, dtype="f")
    assert check.cosines(sample, sample[::-1]) == [[0, 1], [1, 0]]
    with pytest.raises(ValueError):
        check.cosines(sample, sample * 0)
    sample_file = tmp_path / "example.js"
    sample_file.write_text("export const ready = true;", encoding="utf-8")
    with check.local_server({"/fixture.js": sample_file}) as base, httpx.Client(trust_env=False) as local:
        assert local.get(base + "/fixture.js").text == "export const ready = true;"
        assert local.get(base + "/example.js").status_code == 404
        assert local.get(base + "/v1/embeddings").status_code == 404
    valid = {url for url, _, _ in check.runtime.files("english")}
    url = next(iter(valid))
    assert check.allowed("GET", url, valid)
    assert not check.allowed("POST", url, valid)
    assert not check.allowed("GET", url + "?query=test", valid)
    assert not check.allowed("GET", "https://api.openai.com/v1/embeddings", valid)
