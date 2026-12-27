"""The packaged app updates itself: a newer package is published on this computer and installed over the running one.

Usage: python windows/update.py PACKAGE ENVIRONMENT FOLDER     (ENVIRONMENT: a .venv that is already installed)
"""
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile

package, venv, folder = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3])
NAME, NEW = package.name, "99.0.0"
APP = folder / "Pizarra"
USER = {"web/data/matches.json": '[{"id": "p1", "title": "José", "status": "ready", "teams": {}}]', "uploads/p1.mp4": "video", "output/p1/meta.json": "{}",
        "models/mine.pt": "weights", "my notes.txt": "notes"}
BASE = "http://127.0.0.1:8795/"


def call(path, method="GET"):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, method=method), timeout=10) as r:
        return json.load(r)


def wait(what, seconds, test):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if value := test():
                return value
        except (OSError, ValueError):
            pass
        time.sleep(.5)
    raise SystemExit("Timed out: " + what)


with zipfile.ZipFile(package) as z:
    z.extractall(folder)
out = io.BytesIO()
with zipfile.ZipFile(package) as z, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as n:
    for item in z.infolist():
        data = z.read(item)
        if item.filename == "Pizarra/VERSION":
            data = NEW.encode()
        elif item.filename in ("Pizarra/Pizarra.exe", "Pizarra/Pizarra.cmd"):      # in use during the update
            data += b"\0" if item.filename.endswith("exe") else b"\r\nrem new\r\n"
        n.writestr(item, data)
    n.writestr("Pizarra/analytics/brand_new.py", "")
newer = out.getvalue()
subprocess.run(["cmd", "/c", "mklink", "/J", str(APP / ".venv"), str(venv)], check=True)



class Release(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        url = f"http://127.0.0.1:{self.server.server_address[1]}/{NAME}"
        body = newer if self.path.endswith(NAME) else json.dumps(dict(tag_name="v" + NEW, body="- **New**", assets=[
            dict(name=NAME, size=len(newer), browser_download_url=url, digest="sha256:" + hashlib.sha256(newer).hexdigest())])).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


release = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Release)
threading.Thread(target=release.serve_forever, daemon=True).start()
for name, text in USER.items():
    (APP / name).parent.mkdir(parents=True, exist_ok=True)
    (APP / name).write_text(text, encoding="utf-8")
env = dict(os.environ, PIZARRA_TEST="1", PIZARRA_UPDATE_API=f"http://127.0.0.1:{release.server_address[1]}/latest")
app = subprocess.Popen([str(APP / "Pizarra.exe")], cwd=APP, env=env)
try:
    old = wait("start", 120, lambda: call("api/version"))["version"]
    state = call("api/update?check")
    assert state["nueva"]["version"] == NEW and not state["impedimento"], state
    call("api/update/descargar", "POST")
    wait("download", 60, lambda: call("api/update")["trabajo"]["estado"] == "lista")
    call("api/update/instalar", "POST")
    wait("restart", 120, lambda: call("api/version")["version"] == NEW)
    result = call("api/update")["resultado"]
    assert result == dict(ok=True, version=NEW, desde=old), result
    for name, text in USER.items():
        assert (APP / name).read_text(encoding="utf-8") == text, name
    assert (APP / "analytics/brand_new.py").is_file()
    assert (APP / "Pizarra.exe").read_bytes().endswith(b"\0") and b"rem new" in (APP / "Pizarra.cmd").read_bytes()
    assert app.poll() is None                               # still the same console window
    assert list((APP / "copias").glob("*.zip")), "no backup"
    print(f"Updated from {old} to {NEW} with the matches in place")
finally:
    subprocess.run(["taskkill", "/PID", str(app.pid), "/T", "/F"])
