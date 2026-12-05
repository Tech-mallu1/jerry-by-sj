"""Phone <-> PC sync over Wi-Fi.  The PC listens on a port; the phone posts its bundle and gets the merged one back.
Protected by a token (shown in Jerry PC settings, typed once on the phone). Learning items, astrology profiles and learned preferences travel; logins never do."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def make_handler(token, get_bundle, merge_bundle):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _ok(self, obj, code=200):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def _auth(self):
            if self.headers.get("X-Jerry-Token", "") != token:
                self._ok({"error": "bad token"}, 401); return False
            return True

        def do_GET(self):
            if self.path.startswith("/ping"):
                self._ok({"jerry": "pc", "ok": True}); return
            if self.path.startswith("/bundle") and self._auth():
                self._ok(get_bundle())

        def do_POST(self):
            if self.path.startswith("/bundle") and self._auth():
                try:
                    n = int(self.headers.get("Content-Length", "0"))
                    incoming = json.loads(self.rfile.read(n).decode("utf-8"))
                except Exception:
                    self._ok({"error": "bad json"}, 400); return
                self._ok(merge_bundle(incoming))
    return H


class SyncServer:
    def __init__(self, port, token, get_bundle, merge_bundle):
        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), make_handler(token, get_bundle, merge_bundle))
        self.port = self.httpd.server_address[1]
        self.t = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self): self.t.start(); return self

    def stop(self):
        try: self.httpd.shutdown(); self.httpd.server_close()
        except Exception: pass


def local_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()
