"""Put Joey's Claude sign-in code into GitHub (secret CLAUDE_CODE_OAUTH_TOKEN) without copy and paste.

Runs `claude setup-token` (Joey clicks Authorize in the browser), picks the code out of what it prints,
and saves it straight to the tiny-history-studio repository as an encrypted GitHub secret.
The code is never shown on screen and never written to a file.
"""
import base64
import json
import os
import re
import subprocess
import sys
import urllib.request

REPO = "hardyjoey123-cyber/tiny-history-studio"
NAME = "CLAUDE_CODE_OAUTH_TOKEN"
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
TOKEN = re.compile(r"sk-ant-oat\d\d-[A-Za-z0-9_\-]+")


def get_code() -> str:
    print("Step 1: a browser page will open. Click Authorize there, then come back to this window.\n")
    env = dict(os.environ, COLUMNS="1000")
    p = subprocess.Popen(["claude", "setup-token"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    out = b""
    while True:
        chunk = p.stdout.read1(4096) if hasattr(p.stdout, "read1") else p.stdout.read(1)
        if not chunk:
            break
        out += chunk
        text = TOKEN.sub("sk-ant-oat01-(hidden)", ANSI.sub("", chunk.decode("utf-8", "replace")))
        sys.stdout.write(text)
        sys.stdout.flush()
    p.wait()
    text = ANSI.sub("", out.decode("utf-8", "replace"))
    found = TOKEN.findall(text)
    if not found:                                   # the code may be wrapped over two lines
        found = TOKEN.findall(re.sub(r"\r?\n", "", text))
    if found:
        return max(found, key=len)
    print("\nI couldn't pick the code out automatically.")
    import getpass
    return getpass.getpass("Paste the sk-ant-oat code here (right-click pastes; nothing shows), then press Enter: ").strip()


def github_token() -> str:
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=120)
    for line in r.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    sys.exit("Couldn't get your GitHub sign-in from git. Tell Claude.")


def api(method, path, token, body=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}", method=method,
                                 data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "tiny-history-studio-setup"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return r.status, (json.loads(raw) if raw else {})


def main():
    code = get_code()
    if not code.startswith("sk-ant-oat") or len(code) < 50:
        sys.exit(f"\nThat doesn't look like the right code ({len(code)} characters). Nothing was saved.")
    print(f"\nStep 2: got the code ({len(code)} characters). Saving it to GitHub...")
    from nacl import encoding, public
    gh = github_token()
    _, key = api("GET", "actions/secrets/public-key", gh)
    box = public.SealedBox(public.PublicKey(key["key"].encode(), encoding.Base64Encoder()))
    sealed = base64.b64encode(box.encrypt(code.encode())).decode()
    status, _ = api("PUT", f"actions/secrets/{NAME}", gh, {"encrypted_value": sealed, "key_id": key["key_id"]})
    print(f"\nDONE - GitHub saved the Claude code ({len(code)} characters, status {status}). You can close this window.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("\nSomething went wrong:", e.__class__.__name__, str(e)[:200])
    input("\nPress Enter to close.")
