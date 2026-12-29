import io
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from m2a.comfy import ComfyBackend, build_graph, fill_defaults, frame_count
from m2a.spec import load_parts

EX = Path(__file__).resolve().parents[1] / "examples" / "parts.json"


def test_frame_count_matches_official_rule():
    assert frame_count(5) == 124          # template default: 5 s -> 124 frames
    for s in (1, 2.5, 6, 10):
        assert (frame_count(s) - 5) % 17 == 0


def test_graph_wires_refs_and_prompt():
    part = load_parts(EX)[0]
    g = build_graph(part, ["a.png", "b.png"], seed=1)
    r2v = g["r2v"]["inputs"]
    assert r2v["ref_images.ref_image_0"] == ["ref0", 0]
    assert r2v["ref_images.ref_image_1"] == ["ref1", 0]
    assert "<Picture 1> is Kai" in r2v["prompt"] and "Japanese" in r2v["prompt"]
    assert g["sched"]["inputs"]["steps"] == 4


def test_fill_defaults_adds_missing_required():
    g = {"v": {"class_type": "CreateVideo", "inputs": {"fps": 24}}}
    info = {"CreateVideo": {"input": {"required": {
        "fps": ["FLOAT", {"default": 30}], "codec": [["auto", "h264"]], "crf": ["INT", {"default": 8}]}}}}
    fill_defaults(g, info)
    assert g["v"]["inputs"] == {"fps": 24, "codec": "auto", "crf": 8}


class FakeComfy(BaseHTTPRequestHandler):
    graph = None

    def log_message(self, *a):
        pass

    def _send(self, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/upload/image":
            self._send({"name": "ref.png"})
        else:
            FakeComfy.graph = json.loads(body)["prompt"]
            self._send({"prompt_id": "p1"})

    def do_GET(self):
        if self.path == "/object_info":
            self._send({})
        elif self.path.startswith("/history/"):
            self._send({"p1": {"status": {"completed": True, "status_str": "success"},
                               "outputs": {"save": {"images": [{"filename": "x.mp4", "subfolder": "", "type": "output"}]}}}})
        elif self.path.startswith("/view"):
            self._send(b"MP4DATA", "video/mp4")


def test_same_basename_uploads_are_unique(tmp_path, monkeypatch):
    names = []

    def upload(req, timeout):
        assert b'name="overwrite"' not in req.data
        name = re.search(rb'filename="([^"]+)"', req.data).group(1).decode()
        names.append(name)
        return io.BytesIO(json.dumps({"name": "stored_" + name}).encode())

    monkeypatch.setattr("urllib.request.urlopen", upload)
    backend = ComfyBackend("http://localhost")
    for character in ("kai", "ren"):
        path = tmp_path / character / "ref.png"
        path.parent.mkdir()
        path.write_bytes(character.encode())
        assert backend.upload(path) == "stored_" + names[-1]
    assert names[0] != names[1]


def test_backend_round_trip(tmp_path):
    (tmp_path / "refs").mkdir()
    for n in ("kai_sheet.png", "station_plate.png"):
        (tmp_path / "refs" / n).write_bytes(b"png")
    srv = HTTPServer(("127.0.0.1", 0), FakeComfy)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        be = ComfyBackend(f"http://127.0.0.1:{srv.server_port}", usd_per_hour=0.2, poll_s=0.01, base_dir=tmp_path)
        dest = tmp_path / "out.mp4"
        info = be.render(load_parts(EX)[0], dest)
        assert dest.read_bytes() == b"MP4DATA"
        assert info["cost_usd"] >= 0
        assert FakeComfy.graph["save"]["class_type"] == "SaveVideo"
    finally:
        srv.shutdown()
