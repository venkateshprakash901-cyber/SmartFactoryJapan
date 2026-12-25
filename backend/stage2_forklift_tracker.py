
import cv2
import csv
from pathlib import Path
from ultralytics import YOLO

# ==========================================
# 1. PROJECT PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

VIDEO_PATH = BASE_DIR / "uploads" / "factory_test.mp4"
OUTPUT_PATH = BASE_DIR / "outputs" / "stage2_forklift_output.mp4"
CSV_PATH = BASE_DIR / "reports" / "stage2_forklift_tracking.csv"

OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
CSV_PATH.parent.mkdir(parents=True, exist_ok=True)

# ==========================================
# 2. CHECK VIDEO
# ==========================================

if not VIDEO_PATH.exists():
    print("ERROR: Video not found!")
    print(VIDEO_PATH)
    raise SystemExit

# ==========================================
# 3. LOAD YOLO-WORLD MODEL
# ==========================================

print("Loading YOLO-World model...")

model = YOLO("yolov8s-world.pt")

# Custom object classes
model.set_classes(["person", "forklift"])

print("Classes loaded: person, forklift")

# ==========================================
# 4. VIDEO INFORMATION
# ==========================================

cap = cv2.VideoCapture(str(VIDEO_PATH))

if not cap.isOpened():
    print("ERROR: Cannot open video!")
    raise SystemExit

fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 25

total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

cap.release()

# ==========================================
# 5. TRACKING VARIABLES
# ==========================================

worker_ids = set()
forklift_ids = set()

worker_detections = 0
forklift_detections = 0

frame_number = 0
video_writer = None

# ==========================================
# 6. CSV REPORT
# ==========================================

with open(CSV_PATH, "w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "frame",
        "time_seconds",
        "object",
        "track_id",
        "confidence",
        "center_x",
        "center_y"
    ])

    print("\nStarting person and forklift tracking...\n")

    # ======================================
    # 7. YOLO TRACKING
    # ======================================

    results = model.track(
        source=str(VIDEO_PATH),
        stream=True,
        persist=True,
        tracker="bytetrack.yaml",
        conf=0.15,
        iou=0.5,
        imgsz=960,
        verbose=False
    )

    for result in results:

        frame = result.orig_img.copy()

        frame_number += 1

        # Initialize video writer
        if video_writer is None:

            height, width = frame.shape[:2]

            fourcc = cv2.VideoWriter_fourcc(*"mp4v")

            video_writer = cv2.VideoWriter(
                str(OUTPUT_PATH),
                fourcc,
                fps,
                (width, height)
            )

        boxes = result.boxes

        # ==================================
        # 8. PROCESS DETECTIONS
        # ==================================

        if boxes is not None:

            for i in range(len(boxes)):

                box = boxes[i]

                cls_id = int(box.cls[0].item())

                confidence = float(box.conf[0].item())

                object_name = result.names[cls_id].lower()

                if object_name not in ["person", "forklift"]:
                    continue

                # Bounding box coordinates
                coordinates = box.xyxy[0].cpu().tolist()

                x1, y1, x2, y2 = map(int, coordinates)

                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)

                # Tracking ID
                track_id = None

                if boxes.id is not None:

                    track_id = int(boxes.id[i].item())

                # ==================================
                # 9. OBJECT CLASSIFICATION
                # ==================================

                if object_name == "person":

                    color = (0, 255, 0)

                    worker_detections += 1

                    if track_id is not None:
                        worker_ids.add(track_id)

                else:

                    color = (0, 165, 255)

                    forklift_detections += 1

                    if track_id is not None:
                        forklift_ids.add(track_id)

                # ==================================
                # 10. DRAW LABEL
                # ==================================

                label = object_name

                if track_id is not None:
                    label += f" ID:{track_id}"

                label += f" {confidence:.2f}"

                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    color,
                    3
                )

                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 10, 25)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    color,
                    2
                )

                # Object center
                cv2.circle(
                    frame,
                    (center_x, center_y),
                    5,
                    color,
                    -1
                )

                # ==================================
                # 11. SAVE CSV DATA
                # ==================================

                writer.writerow([
                    frame_number,
                    round(frame_number / fps, 2),
                    object_name,
                    track_id if track_id is not None else "NA",
                    round(confidence, 3),
                    center_x,
                    center_y
                ])

        # ==================================
        # 12. DISPLAY PROGRESS
        # ==================================

        if frame_number % 50 == 0:

            print(
                f"Processed {frame_number}/{total_frames}"
            )

        video_writer.write(frame)

# ==========================================
# 13. RELEASE RESOURCES
# ==========================================

if video_writer is not None:
    video_writer.release()

# ==========================================
# 14. FINAL REPORT
# ==========================================

print("\n====================================")
print("SMARTFACTORYJAPAN - STAGE 2 REPORT")
print("====================================")

print("Frames processed:", frame_number)

print("Unique worker tracking IDs:", len(worker_ids))

print("Unique forklift tracking IDs:", len(forklift_ids))

print("Worker detections:", worker_detections)

print("Forklift detections:", forklift_detections)

print("\nOutput video:")
print(OUTPUT_PATH)

print("\nCSV report:")
print(CSV_PATH)

print("\nStage 2 completed!")
