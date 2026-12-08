"""Verifies the LearnOnTheRoad plugin against a running Hermes dashboard (gated, basic auth).

usage: python verify_hermes.py BASE_URL USER PASSWORD [--build URL LANG]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

if len(sys.argv) < 4 or not sys.argv[1].startswith(("http://", "https://")):
    sys.exit(__doc__)
BASE, USER, PASSWORD = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]


def call(method: str, path: str, body: object | None = None, token: str | None = None) -> tuple[int, dict, object]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)  # noqa: S310 - scheme checked above
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            raw, status, headers = (
                resp.read(),
                resp.status,
                {**dict(resp.headers), "set-cookie": resp.headers.get_all("Set-Cookie") or []},
            )
    except urllib.error.HTTPError as err:
        raw, status, headers = (
            err.read(),
            err.code,
            {**dict(err.headers), "set-cookie": err.headers.get_all("Set-Cookie") or []},
        )
    try:
        parsed: object = json.loads(raw)
    except ValueError:
        parsed = raw[:200]
    return status, headers, parsed


def check(label: str, ok: bool, detail: object = "") -> None:
    print(f"[{'OK ' if ok else 'FAIL'}] {label} {detail}")
    if not ok:
        check.failed = True  # type: ignore[attr-defined]


check.failed = False  # type: ignore[attr-defined]

status, _, body = call("GET", "/api/auth/providers")
check("providers", status == 200 and any(p.get("supports_password") for p in body["providers"]), body)

status, headers, body = call(
    "POST", "/auth/password-login", {"provider": "basic", "username": USER, "password": PASSWORD}
)
cookies = headers["set-cookie"]
check(
    "password-login",
    status == 200 and any("hermes_session_rt=" in c for c in cookies),
    [c.split("=", 1)[0] for c in cookies],
)
jar = {}
for part in cookies:
    name, _, rest = part.partition("=")
    jar[name.strip().removeprefix("__Host-").removeprefix("__Secure-")] = rest.split(";", 1)[0]
refresh = jar.get("hermes_session_rt", "")

status, _, body = call("POST", "/auth/native/refresh", {"refresh_token": refresh, "provider": "basic"})
check(
    "native refresh",
    status == 200 and body.get("token_type") == "Bearer",
    {k: body.get(k) for k in ("token_type", "expires_at", "provider")} if isinstance(body, dict) else body,
)
token = body["access_token"]

status, _, body = call("GET", "/api/plugins/carlearn/packages")
check("packages without token -> 401", status == 401, status)

status, _, info = call("GET", "/api/plugins/carlearn/info", token=token)
check("info", status == 200 and info.get("signingKey", {}).get("algorithm") == "Ed25519", info)

status, _, body = call("GET", "/api/plugins/carlearn/packages", token=token)
check("packages", status == 200 and "packages" in body, body)

status, _, body = call(
    "POST", "/api/plugins/carlearn/jobs", {"url": "https://learn.microsoft.com/training/paths/copilot/"}, token
)
check("job without language -> 422 language_required", status == 422 and body.get("error") == "language_required", body)

status, _, body = call(
    "POST", "/api/plugins/carlearn/jobs", {"url": "https://169.254.169.254/latest", "language": "de"}, token
)
check("SSRF url rejected", status in (400, 422) and body.get("error") == "url_rejected", body)

status, _, body = call("GET", "/api/plugins/carlearn/packages/..%2F..%2Fconfig.yaml/download", token=token)
check("traversal id rejected", status in (400, 404, 422), status)

if "--build" in sys.argv:
    url, lang = sys.argv[sys.argv.index("--build") + 1 : sys.argv.index("--build") + 3]
    status, _, job = call("POST", "/api/plugins/carlearn/jobs", {"url": url, "language": lang}, token)
    check("job accepted", status in (200, 201, 202), job)
    job_id = job["job"]["id"] if "job" in job else job["id"]
    deadline = time.time() + 60 * 60
    last = None
    while time.time() < deadline:
        status, _, body = call("GET", f"/api/plugins/carlearn/jobs/{job_id}", token=token)
        current = body.get("job", body)
        line = (current.get("state"), current.get("stage"), current.get("progress"), current.get("message"))
        if line != last:
            print("   ", *line)
            last = line
        if current.get("state") in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(5)
    print("final:", json.dumps(current, ensure_ascii=False)[:1500])
    check("build succeeded", current.get("state") == "succeeded", current.get("error") or "")

sys.exit(1 if check.failed else 0)  # type: ignore[attr-defined]
