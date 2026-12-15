"""Servidor local GeoDoc HTML. No exponer directamente a Internet."""
import json
import sys
import argparse
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from geodoc.sources import igme_search, openalex, crossref, download_pdf, igme_pdf_allowed

class Handler(BaseHTTPRequestHandler):
    def send_payload(self, data, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def json_response(self, value, status=200):
        self.send_payload(json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def valid_host(self):
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def do_GET(self):
        if not self.valid_host():
            self.json_response({"error": "Host no permitido"}, 403)
            return
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self.send_payload((ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/health":
            self.json_response({"service": "geodoc-html", "version": "0.2.0"})
        else:
            self.json_response({"error": "Ruta no encontrada"}, 404)

    def do_POST(self):
        allowed = (f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}")
        if not self.valid_host() or self.headers.get("Origin") not in allowed:
            self.json_response({"error": "Origen no permitido"}, 403)
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError("Petición inválida")
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError("Petición inválida")
            path = urlsplit(self.path).path
            if path == "/api/search":
                src = body.get("source")
                q = str(body.get("query", "")).strip()
                if not q or len(q) > 300:
                    raise ValueError("Consulta inválida")
                limit = min(30, max(1, int(body.get("limit", 10))))
                lo = int(body["from"]) if body.get("from") else None
                hi = int(body["to"]) if body.get("to") else None
                if any(y is not None and not 1500 <= y <= 2100 for y in (lo, hi)) or (lo and hi and lo > hi):
                    raise ValueError("Intervalo inválido")
                if src in ("MAGNA", "GEODE"):
                    rows = igme_search(q, src, limit)
                elif src == "OpenAlex":
                    rows = openalex(q, limit, str(body.get("key", ""))[:300], lo, hi, bool(body.get("oa")))
                elif src == "Crossref":
                    rows = crossref(q, limit, lo, hi)
                else:
                    raise ValueError("Fuente no reconocida")
                self.json_response({"records": [r.to_dict() for r in rows]})
            elif path == "/api/pdf":
                url = str(body.get("url", ""))
                if not igme_pdf_allowed(url):
                    raise ValueError("Solo se permiten PDF oficiales IGME")
                self.send_payload(download_pdf(url), "application/pdf")
            else:
                self.json_response({"error": "Ruta no encontrada"}, 404)
        except (ValueError, TypeError, KeyError):
            self.json_response({"error": "Consulta inválida o documento no permitido"}, 400)
        except Exception:
            self.json_response({"error": "Servicio externo no disponible; revisar fuente, cuota o conectividad"}, 502)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"GeoDoc HTML: http://127.0.0.1:{server.server_port}")
        server.serve_forever()

if __name__ == "__main__":
    main()
