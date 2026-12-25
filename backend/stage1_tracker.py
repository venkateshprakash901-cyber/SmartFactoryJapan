
import cv2
import csv
from pathlib import Path
from collections import defaultdict, deque
from datetime import timedelta
from ultralytics import YOLO

# ==========================================
# SMARTFACTORYJAPAN
# STAGE 1: WORKER & VEHICLE TRACKING
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

VIDEO_PATH = BASE_DIR / "uploads" / "factory_test.mp4"
MODEL_PATH = BASE_DIR / "yolo11n.pt"

OUTPUT_DIR = BASE_DIR / "outputs"
REPORT_DIR = BASE_DIR / "reports"

OUTPUT_DIR.mkdir(exist_ok=True)
REPORT_DIR.mkdir(exist_ok=True)

OUTPUT_VIDEO = OUTPUT_DIR / "stage1_tracking_output.mp4"
OUTPUT_CSV = REPORT_DIR / "stage1_tracking_data.csv"

CONFIDENCE = 0.35

# COCO classes:
# 0 = person
# 2 = car
# 3 = motorcycle
# 5 = bus
# 7 = truck

TRACK_CLASSES = [0, 2, 3, 5, 7]

# ==========================================
# CHECK FILES
# ==========================================

if not VIDEO_PATH.exists():
    raise FileNotFoundError(f"Video not found: {VIDEO_PATH}")

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"YOLO model not found: {MODEL_PATH}")

# ==========================================
# LOAD MODEL
# ==========================================

print("Loading YOLO11 model...")

model = YOLO(str(MODEL_PATH))

# ==========================================
# OPEN VIDEO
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
print("Resolution:", width, "x", height)
print("FPS:", fps)
print("Total frames:", total_frames)

# ==========================================
# VIDEO WRITER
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
# TRACKING HISTORY
# ==========================================

trajectories = defaultdict(
    lambda: deque(maxlen=30)
)

frame_number = 0

unique_workers = set()
unique_vehicles = set()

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
    "Frame",
    "Timestamp_Seconds",
    "Track_ID",
    "Object_Type",
    "Detected_Class",
    "Confidence",
    "Center_X",
    "Center_Y"
])

print("\nStarting worker and vehicle tracking...")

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
            classes=TRACK_CLASSES,
            conf=CONFIDENCE,
            tracker="bytetrack.yaml",
            verbose=False
        )

        worker_count = 0
        vehicle_count = 0

        for result in results:

            if result.boxes is None:
                continue

            if result.boxes.id is None:
                continue

            boxes = result.boxes.xyxy.cpu().numpy()
            track_ids = result.boxes.id.int().cpu().tolist()
            class_ids = result.boxes.cls.int().cpu().tolist()
            confidences = result.boxes.conf.cpu().tolist()

            for box, track_id, class_id, confidence in zip(
                boxes, track_ids, class_ids, confidences
            ):

                x1, y1, x2, y2 = map(int, box)

                center_x = (x1 + x2) // 2
                center_y = (y1 + y2) // 2

                detected_class = model.names[int(class_id)]

                # Classify detected object
                if class_id == 0:

                    object_type = "WORKER"
                    color = (0, 255, 0)

                    unique_workers.add(track_id)
                    worker_count += 1

                else:

                    object_type = "VEHICLE CANDIDATE"
                    color = (255, 165, 0)

                    unique_vehicles.add(track_id)
                    vehicle_count += 1

                # Save movement history
                trajectories[track_id].append(
                    (center_x, center_y)
                )

                # Draw bounding box
                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    color,
                    2
                )

                # Draw label
                label = (
                    f"{object_type} "
                    f"ID:{track_id} "
                    f"{confidence:.2f}"
                )

                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    color,
                    2
                )

                # Draw center point
                cv2.circle(
                    frame,
                    (center_x, center_y),
                    4,
                    color,
                    -1
                )

                # Draw movement trail
                points = list(trajectories[track_id])

                for i in range(1, len(points)):

                    cv2.line(
                        frame,
                        points[i - 1],
                        points[i],
                        color,
                        2
                    )

                # Record tracking information
                timestamp_seconds = (frame_number - 1) / fps

                csv_writer.writerow([
                    frame_number,
                    round(timestamp_seconds, 3),
                    track_id,
                    object_type,
                    detected_class,
                    round(confidence, 3),
                    center_x,
                    center_y
                ])

        # Display statistics
        cv2.putText(
            frame,
            f"Workers: {worker_count}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Vehicles: {vehicle_count}",
            (20, 80),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 165, 0),
            2
        )

        cv2.putText(
            frame,
            f"Frame: {frame_number}/{total_frames}",
            (20, 120),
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
print("SMARTFACTORYJAPAN - STAGE 1 REPORT")
print("====================================")

print("Frames processed:", frame_number)

print("Unique worker IDs:", len(unique_workers))
print("Unique vehicle candidate IDs:", len(unique_vehicles))

print("\nOutput video:", OUTPUT_VIDEO)
print("CSV report:", OUTPUT_CSV)

print("\nStage 1 tracking completed!")
