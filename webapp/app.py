"""GlossDesk Web Demo (Flask + ECharts).

POST /api/process : upload a screenshot (or built-in sample) -> OCR + selective translation
                    -> translated overlay image (data URL) + block table + timing.
GET  /api/stats   : aggregated metrics for the ECharts dashboard.
GET  /api/history : recent translation history (RDS/SQLite) + cache mode (Redis/memory).
GET  /            : demo page.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
import time
from collections import deque
from typing import Dict, List, Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, jsonify, render_template, request  # noqa: E402

from glossdesk.ocr import OcrEngine  # noqa: E402
from glossdesk.storage import CacheStore, HistoryStore  # noqa: E402
from glossdesk.textfilter import load_blocklist, should_translate  # noqa: E402
from glossdesk.maas import MaasConfig  # noqa: E402
from glossdesk.translate import Translator  # noqa: E402

app = Flask(__name__)
_LOCK = threading.Lock()
_OCR: Optional[OcrEngine] = None
_BLOCKLIST = load_blocklist()
_TRANSLATORS: Dict[str, Translator] = {}
_MEASURE = ImageDraw.Draw(Image.new("RGB", (4, 4)))
_STATS = {"requests": 0, "translated": 0, "skipped": 0, "total_ms_sum": 0.0,
          "ocr_ms_sum": 0.0, "tr_ms_sum": 0.0, "cache_hit": 0}
_HISTORY: deque = deque(maxlen=30)
_HIST = HistoryStore()
_CACHE = CacheStore()


def get_ocr() -> OcrEngine:
    global _OCR
    if _OCR is None:
        _OCR = OcrEngine("rapidocr", 0.5, max_side=1600)
    return _OCR


_MAAS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "maas_config.json")


def _maas_config():
    try:
        with open(_MAAS_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if data.get("endpoint") and data.get("api_key"):
            return MaasConfig(endpoint=data["endpoint"], api_key=data["api_key"], model=data.get("model") or "pangu")
    except Exception:
        pass
    return None


def get_translator(backend: str) -> Translator:
    if backend not in _TRANSLATORS:
        maas_cfg = _maas_config() if backend == "maas" else None
        _TRANSLATORS[backend] = Translator(backend, "en", "zh-CN", maas_config=maas_cfg)
    return _TRANSLATORS[backend]


def _font(size: int):
    fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    for name in ("msyh.ttc", "simhei.ttf", "arial.ttf", "DejaVuSans.ttf"):
        path = os.path.join(fonts, name)
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _measure(text: str, size: int):
    f = _font(size)
    box = _MEASURE.textbbox((0, 0), text, font=f)
    return f, box[2] - box[0], box[3] - box[1]


def _bg(arr, x, y, w, h, fallback=(30, 34, 40)):
    height, width = arr.shape[:2]
    pad = 6
    top = arr[max(0, y - pad):y, max(0, x):min(width, x + w)]
    bottom = arr[min(height, y + h):min(height, y + h + pad), max(0, x):min(width, x + w)]
    parts = [p.reshape(-1, 3) for p in (top, bottom) if p.size]
    if not parts:
        return fallback
    med = np.median(np.vstack(parts), axis=0).astype(int)
    return int(med[0]), int(med[1]), int(med[2])


def render_overlay(image_bgr: np.ndarray, pairs) -> Image.Image:
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    base = Image.fromarray(rgb).convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    rects = []
    for b, dst in pairs:
        size = max(8, int(b.h * 0.95))
        _, tw, _ = _measure(dst, size)
        rw = max(b.w, tw) + 6
        rh = b.h + 4
        x0, y0 = b.x - 2, b.y - 2
        bg = _bg(rgb, x0, y0, rw, rh)
        draw.rectangle([x0, y0, x0 + rw, y0 + rh], fill=bg + (255,))
        rects.append((x0, y0, rw, rh, bg, dst))
    base = Image.alpha_composite(base, layer)
    d2 = ImageDraw.Draw(base)
    for x0, y0, rw, rh, bg, dst in rects:
        size = max(8, int((rh - 4) * 0.95))
        f, tw, th = _measure(dst, size)
        lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        fg = (20, 20, 20, 255) if lum > 140 else (255, 255, 255, 255)
        d2.text((x0 + 2, y0 + max(0, (rh - th) // 2) - 1), dst, fill=fg, font=f)
    return base.convert("RGB")


def make_demo_ui() -> np.ndarray:
    width, height = 820, 430
    img = Image.new("RGB", (width, height), (28, 30, 34))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, width, 36], fill=(45, 48, 54))
    d.text((14, 9), "Application Settings", fill=(185, 185, 185), font=_font(16))
    y = 58
    for item in ["General", "Network Settings", "Privacy and Security", "Appearance"]:
        d.text((30, y), item, fill=(232, 232, 232), font=_font(22))
        y += 44
    d.text((30, 240), r"C:\Program Files\GlossDesk\config.json", fill=(150, 200, 150), font=_font(18))
    d.text((30, 276), "OpenMV   Node.js   Rpi   PaddleOCR", fill=(150, 170, 220), font=_font(18))
    d.text((30, 312), "\u65e0\u4eba\u673a\u7cfb\u7edf\u8bbe\u8ba1 \u4e0e \u914d\u7f6e\u5206\u6790", fill=(220, 220, 220), font=_font(20))
    d.text((30, 350), "Automatically download and install updates", fill=(205, 205, 205), font=_font(20))
    d.text((30, 386), "Connection timed out. Retry?", fill=(210, 120, 120), font=_font(20))
    rgb = np.array(img)
    return np.ascontiguousarray(rgb[:, :, ::-1])


def process(image_bgr: np.ndarray, backend: str) -> dict:
    ocr = get_ocr()
    translator = get_translator(backend)
    t0 = time.perf_counter()
    raw = ocr.recognize(image_bgr)
    t1 = time.perf_counter()
    kept = []
    skipped = []
    for b in raw:
        text = b.text.strip()
        if b.h < 6:
            continue
        if should_translate(text, _BLOCKLIST):
            kept.append(b)
        else:
            skipped.append(text)

    before = translator.cache_hit
    kept_texts = [b.text for b in kept]
    dsts: List[Optional[str]] = [None] * len(kept_texts)
    missing = []
    for i, text in enumerate(kept_texts):
        hit = _CACHE.get(backend, text)
        if hit is not None:
            dsts[i] = hit
        else:
            missing.append((i, text))
    if missing:
        translated = translator.translate_batch([t for _, t in missing])
        for (i, text), value in zip(missing, translated):
            dsts[i] = value
            _CACHE.set(backend, text, value)
    dsts = [d if d is not None else "" for d in dsts]
    t2 = time.perf_counter()

    pairs = list(zip(kept, dsts))
    pil = render_overlay(image_bgr, pairs)
    buf = io.BytesIO()
    pil.save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    ocr_ms = (t1 - t0) * 1000
    tr_ms = (t2 - t1) * 1000
    total_ms = (t2 - t0) * 1000
    with _LOCK:
        _STATS["requests"] += 1
        _STATS["translated"] += len(kept)
        _STATS["skipped"] += len(skipped)
        _STATS["total_ms_sum"] += total_ms
        _STATS["ocr_ms_sum"] += ocr_ms
        _STATS["tr_ms_sum"] += tr_ms
        _STATS["cache_hit"] += (translator.cache_hit - before)
        _HISTORY.append({"req": _STATS["requests"], "ocr": round(ocr_ms), "trans": round(tr_ms),
                         "total": round(total_ms), "translated": len(kept), "skipped": len(skipped)})
    blocks = [{"src": b.text, "dst": d, "translated": True} for b, d in pairs]
    blocks += [{"src": s, "dst": "", "translated": False} for s in skipped]
    _HIST.record(backend, blocks)
    return {"ok": True, "image": data_url, "blocks": blocks, "translated": len(kept),
            "skipped": len(skipped), "backend": backend,
            "store": _HIST.mode, "cache_mode": _CACHE.mode,
            "timing": {"ocr_ms": round(ocr_ms), "translate_ms": round(tr_ms), "total_ms": round(total_ms)}}


def stats_snapshot() -> dict:
    with _LOCK:
        n = max(1, _STATS["requests"])
        return {"requests": _STATS["requests"], "translated": _STATS["translated"],
                "skipped": _STATS["skipped"], "cache_hit": _STATS["cache_hit"],
                "avg_total_ms": round(_STATS["total_ms_sum"] / n),
                "avg_ocr_ms": round(_STATS["ocr_ms_sum"] / n),
                "avg_translate_ms": round(_STATS["tr_ms_sum"] / n),
                "history": list(_HISTORY)}


@app.route("/")
def index():
    return render_template("index.html", stats=stats_snapshot(),
                           backend=os.environ.get("GLOSSDESK_WEB_BACKEND", "mymemory"))


@app.route("/api/stats")
def api_stats():
    return jsonify(stats_snapshot())


@app.route("/api/history")
def api_history():
    return jsonify({"store": _HIST.mode, "cache_mode": _CACHE.mode, "history": _HIST.recent(50)})


@app.route("/api/health")
def api_health():
    return jsonify({"ok": True})


@app.route("/api/process", methods=["POST"])
def api_process():
    backend = request.form.get("backend") or os.environ.get("GLOSSDESK_WEB_BACKEND", "mymemory")
    if backend not in ("mymemory", "echo", "maas"):
        backend = "mymemory"
    image = None
    upload = request.files.get("file")
    if upload is not None and upload.filename:
        data = np.frombuffer(upload.read(), np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    elif request.form.get("sample") == "demo":
        image = make_demo_ui()
    if image is None:
        return jsonify({"ok": False, "error": "no image provided"}), 400
    try:
        return jsonify(process(image, backend))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(exc)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
