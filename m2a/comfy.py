"""Render a part on any ComfyUI server running the official MiniMax H3 models.

The graph follows ComfyUI's official template `video_minimax_h3_r2v`
(Comfy-Org/workflow_templates): H3 Ref2VA pruned INT8 + the 4-step turbo LoRA,
reference images in, one video with native audio out.

Only ComfyUI's own HTTP API is used (/upload/image, /prompt, /history, /view),
so the server can be a rented GPU (e.g. Vast.ai or RunPod) or a local card.

    python -m m2a.render parts.json out/ --backend comfy --url http://HOST:8188
"""
from __future__ import annotations

import json
import mimetypes
import random
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .spec import Part

MODELS = {
    "unet": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
    "turbo_lora": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
    "text_encoder": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
    "video_vae": "minimax_h3_video_vae_int8_convrot.safetensors",
    "audio_vae": "minimax_h3_audio_vae_fp32.safetensors",
}
FPS = 24


def frame_count(seconds: float) -> int:
    """Same rule as the official template: at least 5 frames, length = 17k + 5."""
    n = max(5, round(seconds * FPS))
    return n + (5 - n % 17) % 17


def build_prompt_text(part: Part) -> str:
    """Shots + who is on screen + Japanese lines, in the H3 reference format."""
    lines = []
    for i, name in enumerate(part.on_screen, start=1):
        look = part.characters.get(name, "")
        lines.append(f"<Picture {i}> is {name.title()}: {look}.")
    if len(part.refs) > len(part.on_screen):
        lines.append(f"<Picture {len(part.refs)}> is the location.")
    lines.append(part.prompt)
    for d in part.dialogue:
        lang = "Japanese" if d.lang == "ja" else d.lang
        lines.append(f'{d.speaker.title()} says in {lang}: "{d.text}"')
    return "\n".join(lines)


def build_graph(part: Part, ref_names: list[str], width: int = 960, height: int = 544,
                steps: int = 4, seed: int | None = None, prefix: str = "m2a") -> dict:
    """ComfyUI API-format graph. Inputs not set here get server defaults (fill_defaults)."""
    seed = random.randint(0, 2**48) if seed is None else seed
    g: dict[str, dict] = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": MODELS["unet"], "weight_dtype": "default"}},
        "lora": {"class_type": "LoraLoaderModelOnly", "inputs": {
            "model": ["unet", 0], "lora_name": MODELS["turbo_lora"], "strength_model": 1.0}},
        "clip": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": MODELS["text_encoder"], "type": "minimax", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": MODELS["video_vae"]}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": MODELS["audio_vae"]}},
        "r2v": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {
            "clip": ["clip", 0], "vae": ["vae", 0], "audio_vae": ["avae", 0],
            "prompt": build_prompt_text(part), "width": width, "height": height,
            "length": frame_count(part.duration_s), "ref_image_size": "match"}},
        "sampler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "sched": {"class_type": "BasicScheduler", "inputs": {
            "model": ["lora", 0], "scheduler": "simple", "steps": steps, "denoise": 1.0}},
        "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "guider": {"class_type": "BasicGuider", "inputs": {"model": ["lora", 0], "conditioning": ["r2v", 0]}},
        "sample": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["sampler", 0],
            "sigmas": ["sched", 0], "latent_image": ["r2v", 1]}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}},
        "adecode": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["sample", 0], "vae": ["avae", 0]}},
        "video": {"class_type": "CreateVideo", "inputs": {
            "images": ["decode", 0], "audio": ["adecode", 0], "fps": FPS}},
        "save": {"class_type": "SaveVideo", "inputs": {"video": ["video", 0], "filename_prefix": prefix}},
    }
    for i, name in enumerate(ref_names):
        g[f"ref{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        g["r2v"]["inputs"][f"ref_images.ref_image_{i}"] = [f"ref{i}", 0]
    return g


def fill_defaults(graph: dict, object_info: dict) -> dict:
    """Add any required input the graph leaves out, using the server's own defaults.

    Node versions change their widgets (e.g. CreateVideo gained options); asking the
    server keeps this graph valid without pinning every widget by hand."""
    for node in graph.values():
        spec = object_info.get(node["class_type"], {}).get("input", {}).get("required", {})
        for name, conf in spec.items():
            if name in node["inputs"] or any(k.startswith(name + ".") for k in node["inputs"]):
                continue
            kind = conf[0] if conf else None
            opts = conf[1] if len(conf) > 1 and isinstance(conf[1], dict) else {}
            if isinstance(kind, list) and kind:          # combo: first choice
                node["inputs"][name] = opts.get("default", kind[0])
            elif "default" in opts:
                node["inputs"][name] = opts["default"]
    return graph


class ComfyBackend:
    name = "comfy"

    def __init__(self, url: str, usd_per_hour: float = 0.0, poll_s: float = 5.0,
                 timeout_s: float = 3600.0, base_dir: Path = Path(".")):
        self.url = url.rstrip("/")
        self.usd_per_hour = usd_per_hour
        self.poll_s = poll_s
        self.timeout_s = timeout_s
        self.base_dir = base_dir
        self.client_id = uuid.uuid4().hex
        self._info: dict | None = None

    def _get(self, path: str):
        with urllib.request.urlopen(self.url + path, timeout=120) as r:
            return r.read()

    def _post_json(self, path: str, body: dict) -> dict:
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:   # ComfyUI explains validation errors in the body
            raise RuntimeError(f"{path} {e.code}: {e.read().decode(errors='replace')[:2000]}") from None

    def upload(self, path: Path) -> str:
        boundary = uuid.uuid4().hex
        name = f"{uuid.uuid4().hex}_{path.name}"
        ctype = mimetypes.guess_type(path.name)[0] or "image/png"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{name}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode() + path.read_bytes() + \
               f"\r\n--{boundary}--\r\n".encode()
        req = urllib.request.Request(self.url + "/upload/image", data=body,
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)["name"]

    def object_info(self) -> dict:
        if self._info is None:
            self._info = json.loads(self._get("/object_info"))
        return self._info

    def render(self, part: Part, dest: Path) -> dict:
        names = [self.upload(self.base_dir / r) for r in part.refs]
        graph = fill_defaults(build_graph(part, names, prefix=f"m2a/{part.id}"), self.object_info())
        t0 = time.time()
        pid = self._post_json("/prompt", {"prompt": graph, "client_id": self.client_id})["prompt_id"]
        while True:
            hist = json.loads(self._get(f"/history/{pid}")).get(pid)
            if hist:
                status = hist.get("status", {})
                if status.get("status_str") == "error":
                    raise RuntimeError(f"{part.id}: ComfyUI error: {json.dumps(status.get('messages'))[:2000]}")
                if status.get("completed"):
                    break
            if time.time() - t0 > self.timeout_s:
                raise TimeoutError(f"{part.id}: no result after {self.timeout_s:.0f} s")
            time.sleep(self.poll_s)
        render_s = time.time() - t0
        files = [f for out in hist["outputs"].values()
                 for key in ("images", "videos", "gifs") for f in out.get(key, [])
                 if str(f.get("filename", "")).endswith(".mp4")]
        if not files:
            raise RuntimeError(f"{part.id}: finished but no .mp4 in outputs: {list(hist['outputs'])}")
        f = files[0]
        q = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""),
                                    "type": f.get("type", "output")})
        dest.write_bytes(self._get(f"/view?{q}"))
        return {"render_s": round(render_s, 2), "cost_usd": round(render_s / 3600 * self.usd_per_hour, 4)}
