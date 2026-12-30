import json, os, shutil, sqlite3, webbrowser, datetime, pathlib
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = pathlib.Path(__file__).resolve().parent
PORT = 8765
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
URL = f"http://127.0.0.1:{PORT}/"

SHIM = """<!doctype html><meta charset="utf-8"><script>
(()=>{let cb;
const api=async(u,o)=>{const r=await fetch(u,o);if(!r.ok)throw new Error(r.status);return r.json()};
const load=async()=>{const d=await api('/api');cb&&cb({docs:Object.entries(d).map(([id,v])=>({id,data:()=>v})),metadata:{fromCache:false}})};
const write=async(id,data,mode)=>{await api('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id,data,mode})});await load()};
const db={doc:p=>{const id=p.split('/')[1];return{get:async()=>({exists:id in await api('/api')}),set:d=>write(id,d,'set'),update:d=>write(id,d,'update')}},
collection:()=>({onSnapshot:(f,e)=>{cb=f;load().catch(e)}})};
const downloads={save:async({filename,data})=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([data],{type:'text/csv'}));a.download=filename;a.click()}};
window.claude={use:async n=>n=='db'?db:downloads};
})();
</script>"""

def connect():
    new = not (ROOT / "tickets.db").exists()
    con = sqlite3.connect(ROOT / "tickets.db")
    con.execute("CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    if new and (ROOT / "seed.json").exists():
        seed = json.loads((ROOT / "seed.json").read_text(encoding="utf-8"))
        con.executemany("INSERT INTO tickets VALUES(?,?)", [(k, json.dumps(v)) for k, v in seed.items()])
        con.commit()
    return con

def backup(con):
    folder = ROOT / "backups"
    folder.mkdir(exist_ok=True)
    out = sqlite3.connect(folder / f"tickets-{datetime.date.today()}.db")
    con.backup(out)
    out.close()
    cloud(folder / f"tickets-{datetime.date.today()}.db")

def onedrive():
    path = os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive")
    return pathlib.Path(path) / "TicketDesk Backup" if path else None

def cloud(file):
    target = onedrive()
    if target:
        try:
            target.mkdir(exist_ok=True)
            shutil.copy2(file, target / file.name)
        except OSError as error:
            print("OneDrive backup failed:", error)

def patch(con):
    file = ROOT / "update.json"
    if not file.exists():
        return
    u = json.loads(file.read_text(encoding="utf-8"))
    if con.execute("SELECT 1 FROM tickets WHERE id=?", (u["id"],)).fetchone():
        return
    safe = sqlite3.connect(ROOT / "backups" / "before-new-list.db")
    con.backup(safe)
    safe.close()
    now = datetime.datetime.now().astimezone().isoformat()
    with con:
        for key, data in u["add"].items():
            con.execute("INSERT OR IGNORE INTO tickets VALUES(?,?)", (key, json.dumps(data)))
        for key, new in u["change"].items():
            row = con.execute("SELECT data FROM tickets WHERE id=?", (key,)).fetchone()
            if not row:
                continue
            d = json.loads(row[0])
            text = ", ".join(f"{k}: {d.get(k) or 'empty'} -> {v or 'empty'}" for k, v in new.items() if d.get(k, "") != v)
            if not text:
                continue
            d.update(new)
            if key.startswith("A:"):
                d["history"] = [{"at": now, "text": "New asset list: " + text}] + d.get("history", [])
            con.execute("UPDATE tickets SET data=? WHERE id=?", (json.dumps(d), key))
        con.execute("INSERT INTO tickets VALUES(?,?)", (u["id"], "{}"))

class Handler(BaseHTTPRequestHandler):
    def send(self, body, kind="application/json", code=200):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            return self.send("{}", code=403)
        if self.path == "/api":
            rows = CON.execute("SELECT id,data FROM tickets").fetchall()
            return self.send(json.dumps({i: json.loads(d) for i, d in rows}))
        if self.path == "/":
            return self.send(SHIM + (ROOT / "app.html").read_text(encoding="utf-8"), "text/html")
        self.send("{}", code=404)

    def do_POST(self):
        if self.headers.get("Host") not in HOSTS or self.headers.get("Content-Type") != "application/json":
            return self.send("{}", code=403)
        m = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with CON:
            if m["mode"] == "set":
                CON.execute("INSERT INTO tickets VALUES(?,?)", (m["id"], json.dumps(m["data"])))
            else:
                old = json.loads(CON.execute("SELECT data FROM tickets WHERE id=?", (m["id"],)).fetchone()[0])
                old.update(m["data"])
                CON.execute("UPDATE tickets SET data=? WHERE id=?", (json.dumps(old), m["id"]))
        backup(CON)
        self.send("{}")

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    try:
        server = HTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        webbrowser.open(URL)
        raise SystemExit
    CON = connect()
    backup(CON)
    start = sqlite3.connect(ROOT / "backups" / f"start-{datetime.datetime.now():%Y%m%d-%H%M%S}.db")
    CON.backup(start)
    start.close()
    extra = ROOT / "inventory.json"
    if extra.exists() and not CON.execute("SELECT 1 FROM tickets WHERE id LIKE 'A:%'").fetchone():
        safe = sqlite3.connect(ROOT / "backups" / "before-inventory.db")
        CON.backup(safe)
        safe.close()
        with CON:
            for k, d in json.loads(extra.read_text(encoding="utf-8")).items():
                CON.execute("INSERT OR IGNORE INTO tickets VALUES(?,?)", (k, json.dumps(d)))
    patch(CON)
    backup(CON)
    print(f"Backup copies also go to: {onedrive()}" if onedrive() else "OneDrive not found: backups are only on this PC.")
    print("IT Ticket Desk is running. Keep this window open. Close it to stop.")
    webbrowser.open(URL)
    server.serve_forever()
