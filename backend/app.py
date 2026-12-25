
from flask import Flask, render_template, request, jsonify, send_from_directory
from pathlib import Path
import subprocess
import sys
import re
from datetime import datetime

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
ANALYZER = BASE_DIR / "backend" / "safety_analyzer.py"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

app = Flask(
    __name__,
    template_folder="../frontend/templates",
    static_folder="../frontend/static"
)

app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

ALLOWED_EXTENSIONS = {"mp4", "avi", "mov", "mkv"}


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def extract_stats(output):
    labels = {
        "persons": "Persons",
        "helmets": "Helmets",
        "missing_helmets": "Missing Helmets",
        "vests": "Safety Vests",
        "missing_vests": "Missing Vests",
        "masks": "Masks",
        "missing_masks": "Missing Masks"
    }

    stats = {}

    for key, label in labels.items():
        match = re.search(
            rf"{re.escape(label)}\s*:\s*(\d+)",
            output,
            re.IGNORECASE
        )
        stats[key] = int(match.group(1)) if match else 0

    return stats


def find_output_file(prefix, extension, output_text):
    if output_text:
        path_text = output_text.strip().strip('"')
        candidate = Path(path_text)

        if not candidate.is_absolute():
            candidate = BASE_DIR / candidate

        if candidate.is_file():
            return candidate

    files = list(OUTPUT_DIR.glob(f"{prefix}*{extension}"))

    if files:
        return max(files, key=lambda item: item.stat().st_mtime)

    return None


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def analyze_video():

    if "video" not in request.files:
        return jsonify({"error": "Please select a video."}), 400

    video = request.files["video"]

    if not video.filename:
        return jsonify({"error": "No video selected."}), 400

    if not allowed_file(video.filename):
        return jsonify({
            "error": "Upload MP4, AVI, MOV or MKV files only."
        }), 400

    if not ANALYZER.exists():
        return jsonify({
            "error": "backend/safety_analyzer.py not found."
        }), 500

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    extension = video.filename.rsplit(".", 1)[1].lower()

    saved_name = f"factory_{timestamp}.{extension}"
    video_path = UPLOAD_DIR / saved_name

    video.save(video_path)

    command = [
        sys.executable,
        str(ANALYZER),
        "--source",
        str(video_path)
    ]

    try:
        result = subprocess.run(
            command,
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3600
        )

        output = result.stdout + "\n" + result.stderr

        if result.returncode != 0:
            return jsonify({
                "error": "AI analysis failed.",
                "details": output[-4000:]
            }), 500

        video_match = re.search(
            r"Video:\s*(.+)",
            output,
            re.IGNORECASE
        )

        csv_match = re.search(
            r"CSV:\s*(.+)",
            output,
            re.IGNORECASE
        )

        output_video = find_output_file(
            "safety_report_", ".mp4",
            video_match.group(1) if video_match else None
        )

        output_csv = find_output_file(
            "safety_events_", ".csv",
            csv_match.group(1) if csv_match else None
        )

        if output_video is None:
            return jsonify({
                "error": "Analysis completed, but output video was not found.",
                "details": output[-3000:]
            }), 500

        return jsonify({
            "message": "AI safety analysis completed!",
            "stats": extract_stats(output),
            "video_url": f"/outputs/{output_video.name}",
            "csv_url": (
                f"/outputs/{output_csv.name}"
                if output_csv else None
            ),
            "note": "Counts are detections across frames, not unique workers."
        })

    except subprocess.TimeoutExpired:
        return jsonify({
            "error": "Analysis took too long."
        }), 500

    except Exception as error:
        return jsonify({"error": str(error)}), 500


@app.route("/outputs/<path:filename>")
def serve_output(filename):
    return send_from_directory(OUTPUT_DIR, filename)


if __name__ == "__main__":
    print("===================================")
    print(" SMART FACTORY JAPAN AI DASHBOARD")
    print("===================================")
    print("Open: http://127.0.0.1:5000")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
