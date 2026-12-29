// Optional reader-funded searches. Keep credentials, permissions and cached vectors tab-local.
const ROUTER = "https://openrouter.ai/api/v1";
const MODEL = "text-embedding-3-large";
let session, unmount;

export function unitVector(data, dimensions) {
  const invalid = new Error("The model returned an invalid embedding. Try another search model.");
  if ((!Array.isArray(data) && !(data instanceof Float32Array)) ||
      data.length !== dimensions || !data.every(Number.isFinite)) throw invalid;
  const norm = Math.hypot(...data);
  if (!Number.isFinite(norm) || !norm) throw invalid;
  return Float32Array.from(data, value => value / norm);
}

// Never relay provider errors verbatim. They can contain the submitted text or part of a key.
async function post(url, body, signal, token) {
  const headers = {"Content-Type": "application/json"};
  if (token) headers.Authorization = "Bearer " + token;
  let response;
  try {
    response = await fetch(url, {
      method: "POST", headers, body: JSON.stringify(body), signal, credentials: "omit",
      cache: "no-store", redirect: "error", referrerPolicy: "no-referrer"
    });
    if (response.ok) return await response.json();
  } catch {
    throw new Error("Check your connection and any local network permission. A submitted request may already have been processed. Check usage before retrying.");
  }
  const reasons = {
    401: "Access expired or was revoked. Disconnect and reconnect.",
    402: "There are no credits available. Check your account balance.",
    403: "Access denied. Check the service’s allowed viewer origins.",
    429: "The provider reached a rate or spending limit."
  };
  throw new Error((reasons[response.status] || "The provider could not complete this request. Check usage before retrying.") +
                  " You can still use a free model.");
}

function base64url(bytes) {
  return btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}

// https://openrouter.ai/docs/guides/overview/auth/oauth
async function signIn(signal) {
  const state = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)));
  const popup = window.open("about:blank", "_blank", "popup,width=600,height=720");
  if (!popup) throw new Error("Allow a sign-in popup and try again.");
  popup.opener = null;
  const channel = new BroadcastChannel("atlas-" + state);
  try {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
    signal.throwIfAborted();
    const params = new URLSearchParams({
      callback_url: new URL("semantic-callback.html", import.meta.url).href, state,
      code_challenge_method: "S256", code_challenge: base64url(new Uint8Array(digest)),
      key_label: "Paper Atlas", limit: "0.10", expiration: "1-hour"
    });
    const code = await new Promise((resolve, reject) => {
      channel.onmessage = ({data}) => {
        if (data?.state === state && typeof data.code === "string" && data.code) resolve(data.code);
      };
      signal.addEventListener("abort", () => reject(signal.reason), {once: true});
      popup.location.replace("https://openrouter.ai/auth?" + params);
    });
    const result = await post(ROUTER + "/auth/keys",
      {code, code_verifier: verifier, code_challenge_method: "S256"}, signal);
    if (typeof result?.key !== "string" || !result.key) throw new Error("OpenRouter did not authorize this connection.");
    return {url: ROUTER + "/embeddings", model: "openai/" + MODEL, token: result.key};
  } finally {
    channel.close();
    popup.close();
  }
}

function serviceConnection(endpoint, token) {
  let url;
  try { url = new URL(endpoint); } catch { /* Explain the allowed URL format below. */ }
  if (!url || url.username || url.password || url.search || url.hash ||
      !url.pathname.endsWith("/v1/embeddings") ||
      (url.protocol !== "https:" &&
       !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)))) {
    throw new Error("Use an HTTPS or loopback URL ending in /v1/embeddings without credentials or parameters.");
  }
  if (!/^atlas_[A-Za-z0-9_-]{43}$/.test(token)) {
    throw new Error("Enter the temporary pairing code from your service. Never enter an API key here.");
  }
  return {url: url.href, model: MODEL, token};
}

export async function paidEmbedding({query, signal, onProgress, explicit}) {
  const active = session;
  if (!active?.permission) throw new Error("Connect your account and confirm who pays, or choose a free model.");
  if (active.cached?.query === query) return active.cached.vector.slice();
  if (explicit !== true) throw new Error("Submit the search to use your paid connection.");
  if (active.busy) throw new Error("A paid request is still in progress.");
  const request = AbortSignal.any([active.permission.signal, AbortSignal.timeout(45000), signal].filter(Boolean));
  active.busy = true;
  try {
    onProgress?.("Requesting an embedding from your paid connection…");
    request.throwIfAborted();
    const result = await post(active.url, {
      input: query, model: active.model, dimensions: 3072, encoding_format: "float"
    }, request, active.token);
    request.throwIfAborted();
    if (result?.model !== active.model || !Array.isArray(result.data) || result.data.length !== 1) {
      throw new Error("The provider returned an incompatible model or response. Check usage before retrying.");
    }
    const vector = unitVector(result.data[0]?.embedding, 3072);
    active.cached = {query, vector};
    return vector.slice(); // The ranking worker may take ownership of the returned buffer.
  } finally {
    active.busy = false;
  }
}

const controls = `
  <style>
    .connection-settings {padding:14px; border:1px solid var(--rule); border-radius:10px;
      font-size:14px; color:var(--ink); background:var(--paper); line-height:1.45; overflow-wrap:anywhere}
    .connection-settings [hidden] {display:none!important}
    .connection-settings .connection-row {display:flex; align-items:end; flex-wrap:wrap; gap:10px}
    .connection-settings label {display:grid; gap:4px; font-size:13px; font-weight:600; min-width:0}
    .connection-settings .connection-address {flex:1 1 270px}
    .connection-settings input:not([type=checkbox]), .connection-settings select,
    .connection-settings button {font:inherit; font-size:14px; color:var(--ink); background:var(--white);
      border:1px solid var(--rule); border-radius:6px; min-width:0; max-width:100%; min-height:38px; padding:6px 10px}
    .connection-settings button {cursor:pointer; color:white; background:var(--teal); font-weight:600}
    .connection-settings p {color:var(--muted); margin:8px 0 0; font-size:13px}
    .connection-settings a {color:var(--teal); text-decoration:underline}
    .connection-settings .connection-approval {display:flex; align-items:center; gap:8px; margin-top:10px}
    .connection-settings input[type=checkbox] {width:17px; height:17px; accent-color:var(--teal); flex:none}
  </style>
  <section class="connection-settings" aria-label="Your paid search connection">
    <div class="connection-row">
      <label>Pay with
        <select data-route>
          <option value="router">My OpenRouter credits</option>
          <option value="service">My OpenAI service</option>
        </select>
      </label>
      <label class="connection-address" hidden>My service URL
        <input data-endpoint type="url" autocomplete="off" spellcheck="false" value="http://127.0.0.1:8766/v1/embeddings">
      </label>
      <label hidden>Temporary pairing code
        <input data-token type="password" autocomplete="off" placeholder="atlas_…" spellcheck="false">
      </label>
      <button type="button" data-connect></button>
      <button type="button" data-disconnect hidden>Disconnect</button>
    </div>
    <p data-router>OpenRouter sends submitted queries to its provider and charges your credits. Check the suggested
      $0.10 limit and one-hour expiry at sign-in. Disconnect clears this tab.
      <a target="_blank" rel="noreferrer" href="https://openrouter.ai/settings/keys">Revoke the key at OpenRouter</a>.</p>
    <p data-service hidden>Your service sends queries to OpenAI using your account. Never enter an API key here.
      You may need to allow local network access. Stop the service to revoke its code.
      <a target="_blank" rel="noreferrer" href="https://github.com/BurnyCoder/top-ai-papers-visualized-alphaxiv/blob/main/docs/semantic-connections.md">Service setup</a></p>
    <p role="status" data-status></p>
    <label class="connection-approval" hidden><input type="checkbox" data-consent>
      I agree to pay for searches I submit through this connection.</label>
  </section>`;

/** Mounting the controls does not open a connection or grant permission to spend. */
export function setupConnection(container) {
  unmount?.();
  container.innerHTML = controls;
  const field = name => container.querySelector("[data-" + name + "]");
  const route = field("route"), consent = field("consent"), token = field("token");
  const connect = field("connect"), disconnect = field("disconnect"), status = field("status");
  let pending;
  function notify() {
    container.dispatchEvent(new CustomEvent("connectionchange", {detail: {authorized: !!session?.permission}}));
  }
  function render() {
    const service = route.value === "service";
    field("router").hidden = service;
    field("service").hidden = !service;
    token.parentElement.hidden = field("endpoint").parentElement.hidden = !service || !!session;
    consent.parentElement.hidden = !session;
    connect.hidden = !!(pending || session);
    connect.textContent = service ? "Pair service" : "Sign in to OpenRouter";
    disconnect.hidden = !connect.hidden;
    disconnect.textContent = pending ? "Cancel" : "Disconnect";
  }
  function reset() {
    pending?.abort();
    pending = null;
    session?.permission?.abort();
    session = null;
    consent.checked = false;
    token.value = status.textContent = "";
    render();
    notify();
  }
  connect.onclick = async () => {
    if (!isSecureContext) {
      status.textContent = "For paid search, open the viewer over HTTPS or on localhost.";
      return;
    }
    const attempt = pending = new AbortController();
    render();
    try {
      status.textContent = "Finish sign-in in the popup or select Cancel.";
      const signal = AbortSignal.any([attempt.signal, AbortSignal.timeout(300000)]);
      const result = route.value === "service" ? serviceConnection(field("endpoint").value, token.value.trim())
                                              : await signIn(signal);
      signal.throwIfAborted();
      session = result;
      status.textContent = "Your submitted queries will go to " + result.url + ".";
    } catch (error) {
      if (!attempt.signal.aborted) {
        status.textContent = error.name === "Error" ? error.message : "Sign-in failed or expired. You can try again.";
      }
    } finally {
      if (pending === attempt) pending = null;
      token.value = "";
      render();
    }
  };
  consent.onchange = () => {
    if (!session) return;
    session.permission?.abort();
    session.cached = null;
    session.permission = consent.checked ? new AbortController() : null;
    notify();
  };
  route.onchange = disconnect.onclick = reset;
  window.addEventListener("pagehide", reset);
  unmount = () => {
    reset();
    window.removeEventListener("pagehide", reset);
    container.replaceChildren();
  };
  reset();
}
