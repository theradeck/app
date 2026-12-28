"""TheraDeck prototype: capture therapy insights, review them as cards.

python3 app.py                run it here, at http://localhost:8420
python3 app.py --build site   write the static site that theradeck.cc publishes

Standard library only. Run here, notes are stored in data/notes.json. On the
published site there is no server: notes stay in each visitor's own browser.
Both use the same screens from static/, and differ only in their store-*.js.
"""
import argparse
import json
import os
import secrets
import threading
import uuid
from datetime import datetime, timezone
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOST = "127.0.0.1"  # this computer only: there is no real login yet
PORT = 8420
MAX_CHARS = 280     # short enough to stay a one-screen card (also in deck.html)
MAX_THREAD = 24     # a thread is a short label, not a sentence (also in deck.html)
MAX_BODY = 16_384

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
NOTES_FILE = ROOT / "data" / "notes.json"

notes_lock = threading.Lock()
sessions = set()    # in memory, so restarting the server logs everyone out


# ---------- storage ----------

def load_notes():
    """All notes, oldest first."""
    if not NOTES_FILE.exists():
        return []
    return json.loads(NOTES_FILE.read_text(encoding="utf-8"))


def add_note(text, thread=""):
    note = {
        "id": uuid.uuid4().hex,
        "text": text,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with notes_lock:
        notes = load_notes()
        if thread:
            note["thread"] = existing_spelling(thread, notes)
        notes.append(note)
        write_notes(notes)
    return note


def set_thread(note_id, thread):
    """Put a note on a thread, or take it off with "". None if there is no such note."""
    with notes_lock:
        notes = load_notes()
        note = next((n for n in notes if n["id"] == note_id), None)
        if note is None:
            return None
        if thread:
            others = [n for n in notes if n is not note]
            note["thread"] = existing_spelling(thread, others)
        else:
            note.pop("thread", None)
        write_notes(notes)
    return note


def set_text(note_id, text):
    """Reword a note, keeping its date and thread. None if there is no such note."""
    with notes_lock:
        notes = load_notes()
        note = next((n for n in notes if n["id"] == note_id), None)
        if note is None:
            return None
        note["text"] = text
        write_notes(notes)
    return note


def delete_note(note_id):
    """Remove a note for good. Fine if it is already gone."""
    with notes_lock:
        notes = load_notes()
        write_notes([n for n in notes if n["id"] != note_id])


def existing_spelling(thread, notes):
    """"Work" and "work" are one thread: follow the spelling already in use."""
    for note in notes:
        used = note.get("thread", "")
        if used.casefold() == thread.casefold():
            return used
    return thread


def clean_thread(thread):
    """Tidy spaces, and drop ~ marks: they are decoration added on screen."""
    return " ".join(thread.replace("~", " ").split())


def write_notes(notes):
    """Replace the notes file. Call with notes_lock held."""
    NOTES_FILE.parent.mkdir(exist_ok=True)
    # Write beside the real file, then swap, so a crash can't truncate it.
    tmp = NOTES_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(notes, f, indent=2, ensure_ascii=False)
    os.replace(tmp, NOTES_FILE)


# ---------- web ----------

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.send_page("deck.html" if self.logged_in() else "login.html")
        elif self.path == "/store.js":
            self.send_body(200, "text/javascript; charset=utf-8",
                           (STATIC / "store-server.js").read_bytes())
        elif self.path == "/api/notes":
            if not self.logged_in():
                return self.send_json(401, {"error": "Please log in again."})
            try:
                self.send_json(200, load_notes())
            except (OSError, ValueError) as e:
                self.log_error("Could not read notes: %s", e)
                self.send_json(500, {"error": "Your notes file could not be read."})
        else:
            self.send_error(404)

    def do_POST(self):
        length = self.headers.get("Content-Length", "0")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.close_connection = True
            return self.send_json(413, {"error": "That note is too long."})
        body = self.rfile.read(int(length))

        if self.path == "/login":
            # Placeholder: the button is the whole login. Check credentials here later.
            token = secrets.token_urlsafe(32)
            sessions.add(token)
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header(
                "Set-Cookie", f"session={token}; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/logout":
            sessions.discard(self.session_token())
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header(
                "Set-Cookie", "session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/api/notes":
            if not self.logged_in():
                return self.send_json(401, {"error": "Please log in again."})
            self.create_note(body)
        elif self.path.startswith("/api/notes/") and self.path.endswith("/thread"):
            if not self.logged_in():
                return self.send_json(401, {"error": "Please log in again."})
            self.thread_note(self.path.split("/")[3], body)
        elif self.path.startswith("/api/notes/") and self.path.endswith("/text"):
            if not self.logged_in():
                return self.send_json(401, {"error": "Please log in again."})
            self.edit_note(self.path.split("/")[3], body)
        elif self.path.startswith("/api/notes/") and self.path.endswith("/delete"):
            if not self.logged_in():
                return self.send_json(401, {"error": "Please log in again."})
            self.remove_note(self.path.split("/")[3])
        else:
            self.send_error(404)

    def create_note(self, body):
        try:
            data = json.loads(body)
            text = data["text"].strip()
            thread = clean_thread(data.get("thread", ""))
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_json(400, {"error": "That note could not be read."})
        if not text:
            return self.send_json(400, {"error": "Write something first."})
        if len(text) > MAX_CHARS:
            return self.send_json(400, {"error": f"Keep it under {MAX_CHARS} characters."})
        if len(thread) > MAX_THREAD:
            return self.send_json(400, {"error": f"Keep it under {MAX_THREAD} characters."})
        try:
            self.send_json(201, add_note(text, thread))
        except (OSError, ValueError) as e:
            self.log_error("Could not save note: %s", e)
            self.send_json(500, {"error": "Your note could not be saved."})

    def thread_note(self, note_id, body):
        try:
            thread = clean_thread(json.loads(body)["thread"])
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_json(400, {"error": "That thread could not be read."})
        if len(thread) > MAX_THREAD:
            return self.send_json(400, {"error": f"Keep it under {MAX_THREAD} characters."})
        try:
            note = set_thread(note_id, thread)
        except (OSError, ValueError) as e:
            self.log_error("Could not save thread: %s", e)
            return self.send_json(500, {"error": "Your thread could not be saved."})
        if note is None:
            return self.send_json(404, {"error": "That note no longer exists."})
        self.send_json(200, note)

    def edit_note(self, note_id, body):
        try:
            text = json.loads(body)["text"].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_json(400, {"error": "That note could not be read."})
        if not text:
            return self.send_json(400, {"error": "Write something first."})
        if len(text) > MAX_CHARS:
            return self.send_json(400, {"error": f"Keep it under {MAX_CHARS} characters."})
        try:
            note = set_text(note_id, text)
        except (OSError, ValueError) as e:
            self.log_error("Could not save edit: %s", e)
            return self.send_json(500, {"error": "Your change could not be saved."})
        if note is None:
            return self.send_json(404, {"error": "That note no longer exists."})
        self.send_json(200, note)

    def remove_note(self, note_id):
        try:
            delete_note(note_id)
        except (OSError, ValueError) as e:
            self.log_error("Could not delete note: %s", e)
            return self.send_json(500, {"error": "Your note could not be deleted."})
        self.send_json(200, {})

    def session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("session")
        except CookieError:
            return None
        return cookie.value if cookie else None

    def logged_in(self):
        return self.session_token() in sessions

    def send_page(self, name):
        self.send_body(200, "text/html; charset=utf-8", (STATIC / name).read_bytes())

    def send_json(self, status, data):
        self.send_body(status, "application/json", json.dumps(data).encode())

    def send_body(self, status, content_type, body):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


# ---------- the published site ----------

SITE_URL = "https://theradeck.cc/"

# The browser itself then blocks the pages from sending anything anywhere.
POLICY = ("default-src 'none'; script-src 'self' 'unsafe-inline'; "
          "style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'")

LOGIN_FORM = '<form method="post" action="/login"><button>LOG IN</button></form>'
BEGIN = """<a class="button" href="deck.html">BEGIN</a>
  <p>Your notes stay in this browser, on this device. Nothing is uploaded, and there is no account.</p>"""


def build(out):
    """Write the static site: the same pages, with notes kept in the browser."""
    out.mkdir(parents=True, exist_ok=True)
    charset = '<meta charset="utf-8">'
    policy = f'{charset}\n<meta http-equiv="Content-Security-Policy" content="{POLICY}">'

    start = swap((STATIC / "login.html").read_text("utf-8"), charset,
                 f'{policy}\n<link rel="canonical" href="{SITE_URL}">')
    deck = swap((STATIC / "deck.html").read_text("utf-8"), charset,
                f'{policy}\n<meta name="robots" content="noindex">')
    (out / "index.html").write_text(swap(start, LOGIN_FORM, BEGIN), "utf-8")
    (out / "deck.html").write_text(deck, "utf-8")
    (out / "store.js").write_bytes((STATIC / "store-browser.js").read_bytes())
    print(f"Wrote the site to {out}/")


def swap(page, old, new):
    if page.count(old) != 1:
        raise SystemExit(f"Build failed: expected to find this once: {old}")
    return page.replace(old, new)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TheraDeck")
    parser.add_argument("--build", metavar="FOLDER", type=Path,
                        help="write the static site here instead of running the server")
    args = parser.parse_args()
    if args.build:
        build(args.build)
        raise SystemExit

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"TheraDeck is running at http://localhost:{PORT}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
