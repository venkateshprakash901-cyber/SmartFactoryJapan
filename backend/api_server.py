import math, random, threading, time
from flask import Flask, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

FLOOR_W, FLOOR_D = 40.0, 28.0      # metres, must match the 3D floor
_lock = threading.Lock()
_latest = {"workers": [], "forklifts": [], "ts": 0}


def pixel_to_floor(px, py, frame_w, frame_h):
    """Simple mapping for a top-down camera. For an angled camera,
    use the homography version below instead."""
    x = (px / frame_w - 0.5) * FLOOR_W
    z = (py / frame_h - 0.5) * FLOOR_D
    return round(x, 2), round(z, 2)


# Optional: angled camera. Click 4 floor points in the video and measure
# the same 4 points on the real floor (metres, origin at floor centre).
# import cv2, numpy as np
# SRC = np.float32([[x1, y1], [x2, y2], [x3, y3], [x4, y4]])   # pixels
# DST = np.float32([[-20, -14], [20, -14], [20, 14], [-20, 14]])  # metres
# H = cv2.getPerspectiveTransform(SRC, DST)
# def pixel_to_floor(px, py, fw, fh):
#     p = cv2.perspectiveTransform(np.float32([[[px, py]]]), H)[0][0]
#     return round(float(p[0]), 2), round(float(p[1]), 2)


def publish(workers_px, forklifts_px, frame_w, frame_h):
    """Each item is (track_id, x1, y1, x2, y2) in pixels.
    Uses the bottom-centre of the box (the feet / wheels)."""
    def conv(items):
        out = []
        for tid, x1, y1, x2, y2 in items:
            x, z = pixel_to_floor((x1 + x2) / 2, y2, frame_w, frame_h)
            out.append({"id": tid, "x": x, "z": z})
        return out

    with _lock:
        _latest["workers"] = conv(workers_px)
        _latest["forklifts"] = conv(forklifts_px)
        _latest["ts"] = time.time()


@app.get("/api/detections")
def detections():
    with _lock:
        return jsonify(_latest)


def start_server(port=5000):
    threading.Thread(
        target=lambda: app.run(port=port, threaded=True, use_reloader=False),
        daemon=True,
    ).start()


if __name__ == "__main__":
    # Test mode: fake moving detections so you can check the dashboard
    # without running a detector.
    start_server()
    t = 0.0
    while True:
        t += 0.1
        with _lock:
            _latest["workers"] = [
                {"id": 1, "x": -10 + 4 * math.cos(t), "z": 6 + 2 * math.sin(t)},
                {"id": 2, "x": 12 + 3 * math.cos(t * .7), "z": 5 + 3 * math.sin(t * .7)},
            ]
            _latest["forklifts"] = [{"id": 1, "x": 16 * math.sin(t * .4), "z": -3.5}]
            _latest["ts"] = time.time()
        time.sleep(0.1)