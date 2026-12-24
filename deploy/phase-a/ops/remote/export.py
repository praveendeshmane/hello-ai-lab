import hashlib,http.server,time
from pathlib import Path
data=Path('/var/lib/hello-a14/verified.tgz').read_bytes()
digest=hashlib.sha256(data).hexdigest()
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path!='/'+digest:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
with http.server.HTTPServer(('127.0.0.1',18081),Handler) as srv:
    srv.timeout=5
    end=time.monotonic()+1200
    while time.monotonic()<end: srv.handle_request()
