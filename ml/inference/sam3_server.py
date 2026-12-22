"""Presta SAM 3 de este equipo al servidor web. Solo escucha en 127.0.0.1; se llega por túnel SSH.

Uso: python -m ml.inference.sam3_server
"""

import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

import cv2
import numpy as np

from . import sam3

PORT = 8765
LIMIT = 40 * 1024 * 1024
gpu = Lock()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        content = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self.reply(200 if self.path == "/health" and sam3.available() else 503, {})

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if self.path != "/detect" or not 0 < size <= LIMIT:
            return self.reply(400, {})
        image = cv2.imdecode(np.frombuffer(self.rfile.read(size), np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return self.reply(400, {})
        with gpu:
            items = sam3.detect(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        for item in items:
            png = cv2.imencode(".png", item["pixels"].astype(np.uint8) * 255)[1]
            item["pixels"] = base64.b64encode(png).decode()
        self.reply(200, items)


if __name__ == "__main__":
    if sam3.REMOTE:
        raise SystemExit("Quita COTA_SAM3_URL: este equipo es el que tiene la GPU.")
    sam3.load()
    print(f"SAM 3 listo en 127.0.0.1:{PORT}. Ctrl+C para detener.", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
