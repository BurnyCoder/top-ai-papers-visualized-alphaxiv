"""Production-only correction of invalid Qwen output. Keep the held-out protocol frozen."""
import json
from time import perf_counter

import httpx

from .hierarchy_naming import LocalNamer, fingerprint, request_body, validate_name
from .io import LOG, now


def retry_body(task, index):
    """Request a specific short phrase. Keep the original numbered papers and citations."""
    body = request_body(task, 1 if index % 2 == 0 else 2)
    body["seed"] = 101 + index
    body["messages"][0]["content"] += (
        " Write a descriptive phrase with two to five words separated by spaces. "
        "For a one-word topic, also identify the system, application or method in the papers.")
    schema = body["response_format"]["json_schema"]["schema"]["properties"]
    # llama.cpp supports anchored JSON Schema patterns. Independently validate the response too.
    # https://github.com/ggml-org/llama.cpp/blob/b13735/grammars/README.md#json-schemas--gbnf
    word = "[A-Za-z0-9][A-Za-z0-9+-]*"
    schema["name"] = {"type":"string", "pattern":f"^{word}( {word}){{1,4}}$"}
    schema["evidence"]["maxItems"] = 2
    return body


class ReleaseNamer(LocalNamer):
    """Use the ordinary three attempts first. Preserve every rejection before a stricter retry."""

    def _one(self, task):
        key = fingerprint([self.settings, "release-retry-v1", task, retry_body(task, 0), retry_body(task, 1)])
        with self.lock:
            hit = self.db.execute("SELECT result FROM accepted WHERE key=?", (key,)).fetchone()
        if hit:
            return dict(json.loads(hit[0]), cached=True)
        row = super()._one(task)
        if not row["error"]:
            return row
        row.update(key=key, recovery=True)
        for i in range(3):
            body = retry_body(task, i)
            prompt = json.dumps(body, ensure_ascii=False)
            LOG.info("Production retry input node=%d\n%s", row["node"], prompt)
            response = ""
            started = perf_counter()
            try:
                reply = self._request(body)
                response = json.dumps(reply, ensure_ascii=False)
                choice = reply["choices"][0]
                if choice["finish_reason"] != "stop" or choice["message"].get("reasoning_content"):
                    raise ValueError("Incomplete output or unexpected reasoning")
                name, evidence = validate_name(choice["message"]["content"], row["representatives"])
                row.update(name=name, evidence=evidence, error=None)
            except (ValueError, KeyError, TypeError, IndexError, httpx.HTTPError) as exc:
                if isinstance(exc, httpx.HTTPStatusError):
                    response = exc.response.text
                row["error"] = str(exc) or type(exc).__name__
                row["errors"].append(row["error"])
            seconds = perf_counter()-started
            row["seconds"] += seconds
            row["attempts"] += 1
            LOG.info("Production retry output node=%d error=%s\n%s", row["node"], row["error"], response)
            with self.lock, self.db:
                self.db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?,?)",
                                (now(), row["node"], key, prompt, response, row["error"], seconds))
                if not row["error"]:
                    self.db.execute("INSERT INTO accepted VALUES(?,?)", (key, json.dumps(row)))
            if not row["error"]:
                break
            if not response:
                raise RuntimeError(f"No response from local server for node {row['node']}")
        return row
