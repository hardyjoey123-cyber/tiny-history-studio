"""The local status page: http://127.0.0.1:8830 (only this computer can open it)."""
from __future__ import annotations

import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import paths, show, worker

TOKEN = ""


def act(name: str) -> dict:
    q = worker.load()
    if name == "pause":
        q["paused"] = True
        worker.save(q)
        return {"ok": True, "message": "Paused. Work in progress stops at the next checkpoint and continues when you press Resume."}
    if name == "resume":
        q["paused"] = False
        worker.save(q)
        return {"ok": True, "message": "Resumed."}
    if name == "stop":
        worker.stop_event.set()
        return {"ok": True, "message": "The studio is stopping. Unfinished work continues next time it starts."}
    if name == "make_now":
        if any(j["status"] in ("queued", "running") for j in q["jobs"]):
            return {"ok": False, "message": "An episode is already being made."}
        import datetime as dt
        today = dt.date.today().isoformat()
        made = [j for j in q["jobs"] if (j.get("day_key") or "").startswith(today)]
        key = today if not made else f"{today}#{len(made) + 1}"
        j = worker.add_job(q, worker.next_number(q), key, "made by hand from the status page")
        worker.save(q)
        return {"ok": bool(j), "message": f"Episode {j['number']} is queued." if j else "Could not queue an episode."}
    if name.startswith("retry:"):
        n = int(name.split(":")[1])
        for j in q["jobs"]:
            if j["number"] == n and j["status"] == "failed":
                j.update(status="queued", attempts=0, not_before=None, error="retry requested")
                worker.save(q)
                return {"ok": True, "message": f"Episode {n} will be tried again."}
        return {"ok": False, "message": "Nothing to retry."}
    return {"ok": False, "message": "Unknown action."}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body: bytes, ctype="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, PAGE.replace("__TOKEN__", TOKEN).replace("__SHOWNAME__", show.name()).encode(), "text/html; charset=utf-8")
        if u.path == "/api/status":
            return self._send(200, json.dumps(worker.status()).encode())
        if u.path.startswith("/files/"):
            return self._file(unquote(u.path[len("/files/"):]))
        self._send(404, b'{"error":"not found"}')

    do_HEAD = do_GET

    def do_POST(self):
        if self.headers.get("X-Token") != TOKEN:
            return self._send(403, b'{"ok":false,"message":"not allowed"}')
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            body = {}
        if urlparse(self.path).path == "/api/act":
            return self._send(200, json.dumps(act(str(body.get("name", "")))).encode())
        self._send(404, b'{"error":"not found"}')

    def _file(self, rel: str):
        p = (paths.ROOT / rel).resolve()
        allowed = [paths.OUTPUT.resolve(), paths.EPISODES.resolve(), paths.SERIES.resolve()]
        if not any(str(p).startswith(str(a)) for a in allowed) or not p.is_file():
            return self._send(404, b'{"error":"not found"}')
        size = p.stat().st_size
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        if p.suffix in (".md", ".txt", ".srt", ".json"):
            ctype = "text/plain; charset=utf-8"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        code = 200
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            try:
                start = int(a) if a else max(0, size - int(b))
                end = int(b) if a and b else size - 1
            except ValueError:
                start, end = 0, size - 1
            end = min(end, size - 1)
            code = 206
        length = max(0, end - start + 1)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with p.open("rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(1 << 16, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (ConnectionError, OSError):
            pass


def start(port: int, token: str) -> ThreadingHTTPServer:
    global TOKEN
    TOKEN = token
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True, name="status-page").start()
    return httpd


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cartoon Studio</title>
<style>
:root{--bg:#f4efe6;--card:#fffdf8;--ink:#2b2440;--muted:#6d6680;--line:#e3dccd;--red:#e23e3a;--yellow:#fac42e;--teal:#28aa9e;--blue:#4076cc}
@media (prefers-color-scheme:dark){:root{--bg:#1c1a24;--card:#26232f;--ink:#f1ecf8;--muted:#a9a3b8;--line:#3a3646}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 "Segoe UI",system-ui,sans-serif}
header{display:flex;align-items:center;gap:14px;padding:18px 24px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.logo{font:900 26px Impact,"Segoe UI Black",sans-serif;letter-spacing:.5px;background:var(--red);color:var(--yellow);padding:4px 14px;border-radius:10px;transform:rotate(-2deg)}
.state{font-weight:700}.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;background:var(--teal)}
.paused .dot{background:#d9a21b}main{max-width:1180px;margin:0 auto;padding:20px 16px 60px}
button{font:600 15px "Segoe UI",sans-serif;border:2px solid var(--ink);background:var(--card);color:var(--ink);border-radius:10px;padding:7px 14px;cursor:pointer}
button.primary{background:var(--ink);color:var(--card)}button:disabled{opacity:.4;cursor:default}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:14px 0}
h2{font-size:18px;margin:0 0 10px}.bar{height:12px;background:var(--line);border-radius:6px;overflow:hidden;margin:8px 0}
.bar i{display:block;height:100%;background:var(--teal);transition:width .4s}.muted{color:var(--muted);font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:16px}
.ep{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.ep img,.ep video{width:100%;aspect-ratio:9/16;object-fit:cover;display:block;background:#000;cursor:pointer}
.ep .b{padding:10px 12px}.ep .t{font-weight:700}.ep a{color:var(--blue);font-size:14px;margin-right:10px}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
.tag{display:inline-block;font-size:12px;font-weight:700;padding:1px 8px;border-radius:20px;background:var(--line)}
.done{background:#c9eee6;color:#145d55}.failed{background:#f7d0cf;color:#8b1f1c}.running{background:#fff0bf;color:#7a5a00}
pre{white-space:pre-wrap;font:13px/1.4 Consolas,monospace;background:var(--bg);padding:10px;border-radius:8px}
#msg{min-height:20px}
</style></head><body>
<header><span class="logo">__SHOWNAME__</span><b>Cartoon Studio</b><span id="state" class="state"></span><span style="flex:1"></span>
<button id="pause">Pause</button><button id="make" class="primary">Make the next episode now</button><button id="stop">Stop the studio</button></header>
<main>
<div id="msg" class="muted"></div>
<div class="card" id="now"><h2>Right now</h2><div id="nowtxt" class="muted">Loading…</div><div class="bar"><i id="nowbar" style="width:0"></i></div><div id="nowinfo" class="muted"></div></div>
<h2 style="margin-top:22px">Finished episodes</h2><div class="grid" id="eps"></div>
<div class="card"><h2>All episodes</h2><table id="jobs"></table></div>
<div class="card"><h2>Settings in use</h2><div id="info" class="muted"></div></div>
</main>
<script>
const TOKEN="__TOKEN__";const $=id=>document.getElementById(id);let last=null,openPlayer=null;
async function act(name){const r=await fetch('/api/act',{method:'POST',headers:{'Content-Type':'application/json','X-Token':TOKEN},body:JSON.stringify({name})});
 const j=await r.json();$('msg').textContent=j.message||'';refresh();}
$('pause').onclick=()=>act(last&&last.paused?'resume':'pause');$('make').onclick=()=>act('make_now');
$('stop').onclick=()=>{if(confirm('Stop the studio? It starts again the next time you sign in to Windows.'))act('stop')};
const STAGES={writing:'Writing the script',voices:'Recording the voices',timeline:'Timing the shots',preview:'Drawing the preview',review:'Checking frames and repairing',final:'Drawing the final video',verify:'Checking the finished file',package:'Making the cover and post text',starting:'Starting'};
function esc(s){return String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function f(p){return '/files/'+p.split('/').map(encodeURIComponent).join('/')}
function render(s){last=s;const st=$('state');st.className='state'+(s.paused?' paused':'');st.innerHTML='<span class="dot"></span>'+(s.paused?'Paused':'Running');
 $('pause').textContent=s.paused?'Resume':'Pause';
 const L=s.live;if(L.number){$('nowtxt').innerHTML='<b>Episode '+L.number+'</b> — '+esc(STAGES[L.stage]||L.stage)+(L.msg?' · '+esc(L.msg):'');$('nowbar').style.width=L.pct+'%';}
 else{$('nowtxt').textContent=s.paused?'Paused. Press Resume to continue.':'Nothing is being made right now.';$('nowbar').style.width='0';}
 $('nowinfo').textContent='Next episode: '+s.next+' · '+s.per_day+' per day · Disk free: '+s.disk_free_gb+' GB';
 $('make').disabled=s.jobs.some(j=>j.status==='queued'||j.status==='running');
 const eps=$('eps');const sig=JSON.stringify(s.outputs.map(o=>o.video+o.made));
 if(eps.dataset.sig!==sig){eps.dataset.sig=sig;eps.innerHTML=s.outputs.length?'':'<div class="muted">No finished episodes yet.</div>';
  for(const o of s.outputs){const d=document.createElement('div');d.className='ep';
   d.innerHTML=(o.cover?'<img src="'+f(o.cover)+'" alt="cover">':'<video src="'+f(o.video)+'" preload="metadata"></video>')+
   '<div class="b"><div class="t">'+esc(o.title)+'</div><div class="muted">'+esc(o.made.replace('T',' '))+' · '+o.size_mb+' MB</div>'+
   o.files.filter(x=>!x.endsWith('.mp4')&&!x.endsWith('.png')).map(x=>'<a target="_blank" href="'+f(x)+'">'+esc(x.split('/').pop())+'</a>').join('')+
   '<a href="'+f(o.video)+'" download>download video</a></div>';
   const m=d.firstChild;m.onclick=()=>{const v=document.createElement('video');v.src=f(o.video);v.controls=true;v.autoplay=true;m.replaceWith(v);};eps.appendChild(d);}}
 $('jobs').innerHTML='<tr><th>Ep</th><th>Title</th><th>Status</th><th>Day</th><th>Notes</th></tr>'+s.jobs.map(j=>'<tr><td>'+j.number+'</td><td>'+esc(j.title)+
  (j.preview?' <a target="_blank" href="'+f(j.preview)+'">preview</a>':'')+'</td><td><span class="tag '+j.status+'">'+j.status+'</span></td><td>'+esc(j.day_key)+'</td><td>'+esc(j.error||j.why||'')+
  (j.status==='failed'?' <button onclick="act(\'retry:'+j.number+'\')">Try again</button>':'')+'</td></tr>').join('');
 $('info').innerHTML='Script writer: '+esc(s.writer==='codex_cli'?'Codex on your ChatGPT plan, with ready-made scripts as backup':s.writer==='claude_cli'?'Claude on your Claude plan, with ready-made scripts as backup':s.writer)+
  '<br>Frame review: '+esc(s.vision==='codex_cli'?'technical checks + Codex looking at the frames':s.vision==='claude_cli'?'technical checks + Claude looking at the frames':'technical checks only')+
  '<br>AI calls today: '+s.calls_today+' of '+s.calls_cap+' allowed · Paid services: none'+
  '<br>Episodes start after '+s.earliest_hour+':00 · Change settings in cartoons\\config.toml';}
async function refresh(){try{render(await (await fetch('/api/status')).json())}catch(e){$('state').textContent='Not running'}}
refresh();setInterval(refresh,3000);
</script></body></html>"""
