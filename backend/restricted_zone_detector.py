
import cv2
import csv
import json
import numpy as np

from pathlib import Path
from datetime import timedelta
from ultralytics import YOLO

# ==========================================
# SMARTFACTORYJAPAN
# RESTRICTED ZONE VIOLATION DETECTOR
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

VIDEO_PATH = BASE_DIR / "uploads" / "factory_test.mp4"
MODEL_PATH = BASE_DIR / "yolo11n.pt"
ZONE_PATH = BASE_DIR / "restricted_zones.json"

OUTPUT_DIR = BASE_DIR / "outputs"
REPORT_DIR = BASE_DIR / "reports"

OUTPUT_DIR.mkdir(exist_ok=True)
REPORT_DIR.mkdir(exist_ok=True)

OUTPUT_VIDEO = OUTPUT_DIR / "restricted_zone_output.mp4"
OUTPUT_CSV = REPORT_DIR / "restricted_zone_violations.csv"

CONFIDENCE = 0.40

# ==========================================
# CHECK REQUIRED FILES
# ==========================================

for path in [VIDEO_PATH, MODEL_PATH, ZONE_PATH]:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

# ==========================================
# LOAD RESTRICTED ZONE
# ==========================================

with open(ZONE_PATH, "r") as file:
    zone_data = json.load(file)

zone_polygon = np.array(
    zone_data["points"],
    dtype=np.int32
).reshape((-1, 1, 2))

# ==========================================
# LOAD YOLO MODEL
# ==========================================

print("Loading YOLO11 model...")

model = YOLO(str(MODEL_PATH))

# ==========================================
# OPEN INPUT VIDEO
# ==========================================

cap = cv2.VideoCapture(str(VIDEO_PATH))

if not cap.isOpened():
    raise RuntimeError("Cannot open factory video!")

width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 25

total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

print("Video loaded successfully!")
print(f"Resolution: {width} x {height}")
print(f"FPS: {fps}")
print(f"Total frames: {total_frames}")

# ==========================================
# OUTPUT VIDEO
# ==========================================

fourcc = cv2.VideoWriter_fourcc(*"mp4v")

writer = cv2.VideoWriter(
    str(OUTPUT_VIDEO),
    fourcc,
    fps,
    (width, height)
)

if not writer.isOpened():
    cap.release()
    raise RuntimeError("Cannot create output video!")

# ==========================================
# CSV REPORT
# ==========================================

csv_file = open(
    OUTPUT_CSV,
    "w",
    newline="",
    encoding="utf-8"
)

csv_writer = csv.writer(csv_file)

csv_writer.writerow([
    "Worker_ID",
    "Frame_Number",
    "Timestamp_Seconds",
    "Timestamp",
    "Event"
])

# ==========================================
# TRACKING VARIABLES
# ==========================================

frame_number = 0
violation_count = 0

inside_tracks = set()

print("\nStarting AI restricted-zone detection...")

# ==========================================
# PROCESS VIDEO
# ==========================================

try:

    while True:

        ret, frame = cap.read()

        if not ret:
            break

        frame_number += 1

        results = model.track(
            frame,
            persist=True,
            classes=[0],
            conf=CONFIDENCE,
            tracker="bytetrack.yaml",
            verbose=False
        )

        current_inside_tracks = set()

        # Draw restricted zone
        overlay = frame.copy()

        cv2.fillPoly(
            overlay,
            [zone_polygon],
            (0, 0, 255)
        )

        frame = cv2.addWeighted(
            overlay,
            0.20,
            frame,
            0.80,
            0
        )

        cv2.polylines(
            frame,
            [zone_polygon],
            True,
            (0, 0, 255),
            3
        )

        # Process detected workers
        for result in results:

            if result.boxes is None:
                continue

            if result.boxes.id is None:
                continue

            boxes = result.boxes.xyxy.cpu().numpy()

            track_ids = (
                result.boxes.id.int().cpu().tolist()
            )

            for box, track_id in zip(boxes, track_ids):

                x1, y1, x2, y2 = map(int, box)

                # Bottom-centre foot position
                foot_x = (x1 + x2) // 2
                foot_y = y2

                # Check polygon membership
                position = cv2.pointPolygonTest(
                    zone_polygon,
                    (float(foot_x), float(foot_y)),
                    False
                )

                is_inside = position >= 0

                if is_inside:

                    current_inside_tracks.add(track_id)

                    color = (0, 0, 255)
                    label = f"VIOLATION ID: {track_id}"

                    # Record new entry only
                    if track_id not in inside_tracks:

                        violation_count += 1

                        seconds = frame_number / fps

                        timestamp = str(
                            timedelta(seconds=seconds)
                        )

                        csv_writer.writerow([
                            track_id,
                            frame_number,
                            round(seconds, 2),
                            timestamp,
                            "Restricted Zone Entry"
                        ])

                        print(
                            f"ALERT: Worker {track_id} "
                            f"entered restricted zone at {timestamp}"
                        )

                else:

                    color = (0, 255, 0)
                    label = f"Worker ID: {track_id}"

                # Draw worker bounding box
                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    color,
                    2
                )

                # Draw worker ID
                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2
                )

                # Draw foot position
                cv2.circle(
                    frame,
                    (foot_x, foot_y),
                    5,
                    color,
                    -1
                )

        inside_tracks = current_inside_tracks

        # Display violation counter
        cv2.putText(
            frame,
            f"Total Violations: {violation_count}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 0, 255),
            2
        )

        cv2.putText(
            frame,
            f"Frame: {frame_number}/{total_frames}",
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        writer.write(frame)

        if frame_number % 50 == 0:
            print(
                f"Processed {frame_number}/{total_frames}"
            )

finally:

    cap.release()
    writer.release()
    csv_file.close()

    cv2.destroyAllWindows()

# ==========================================
# FINAL REPORT
# ==========================================

print("\n====================================")
print("SMARTFACTORYJAPAN DETECTION REPORT")
print("====================================")

print(f"Frames processed: {frame_number}")
print(f"Total violation events: {violation_count}")

print(f"Output video: {OUTPUT_VIDEO}")
print(f"CSV report: {OUTPUT_CSV}")

print("\nDetection completed successfully!")
