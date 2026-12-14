"""a local stand-in for api.telegram.org: every sendMessage text is appended to the file given (one JSON line each)"""
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer


def serve(out, port=0):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            q = urllib.parse.parse_qs(self.rfile.read(n).decode())
            with open(out, "a") as fh:
                fh.write(json.dumps({"path": self.path, "text": q.get("text", [""])[0]}) + "\n")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_address[1]}"


if __name__ == "__main__":
    s, url = serve(sys.argv[1], int(sys.argv[2]))
    print(url, flush=True)
    threading.Event().wait()
