"""只读监控。历史记录只保留事件元数据。"""
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from time import time
from urllib.parse import urlsplit

from rules import ROOT
from pipeline import milliseconds


class Monitor:
    def __init__(self, path):
        self.lock = Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS events "
                        "(id INTEGER PRIMARY KEY, utc REAL, wait_ms REAL, people INTEGER, tier TEXT)")
        self.status = {"ready": False}
        self.image = None
        self.updated = 0

    def publish(self, status, image, event):
        with self.lock:
            if event:
                with self.db:
                    self.db.execute("INSERT INTO events(utc,wait_ms,people,tier) VALUES(?,?,?,?)",
                                    (time(), event["confirmed_ms"] - event["start_ms"],
                                     event["count"], status["tier"]))
            self.status, self.image, self.updated = status, image, milliseconds()

    def read(self, path):
        with self.lock:
            age = milliseconds() - self.status.get("read_ms", self.updated)
            ready = self.image is not None and 0 <= age < 3000
            if path == "/api/health":
                return (200 if ready else 503), "application/json", json.dumps(
                    dict(self.status, ready=ready, age_ms=round(age, 1) if self.image else None,
                         progress="running" if ready else "stalled" if self.image else "starting",
                         inference_age_ms=round(milliseconds()-self.updated, 1) if self.image else None)).encode()
            if path == "/api/events":
                rows = self.db.execute("SELECT id,utc,wait_ms,people,tier FROM events "
                                       "ORDER BY id DESC LIMIT 20").fetchall()
                return 200, "application/json", json.dumps(rows).encode()
            if path == "/preview.jpg" and ready:
                return 200, "image/jpeg", self.image
            if path == "/":
                return 200, "text/html; charset=utf-8", (ROOT / "index.html").read_bytes()
            return (503 if path == "/preview.jpg" else 404), "text/plain", b""


def make_server(monitor, port):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def do_GET(self):
            code, mime, body = monitor.read(urlsplit(self.path).path)
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = False
    return server
