import cv2
import os
import csv
import math
import time
from ultralytics import YOLO
from api_server import start_server, publish

# =====================================
# STAGE 4 - WORKER + FORKLIFT SAFETY
# (with live dashboard connection)
# =====================================

# Load YOLO-World model
model = YOLO("yolov8s-worldv2.pt")

# Detect both workers and forklifts
model.set_classes([
    "person",
    "forklift",
    "industrial forklift truck",
    "warehouse forklift"
])

# File paths
video_path = "uploads/worker_forklift.mp4"

output_path = "outputs/worker_forklift_safety.mp4"

csv_path = "outputs/worker_forklift_safety_report.csv"

os.makedirs("outputs", exist_ok=True)

# Open input video
cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    print("ERROR: Cannot open worker_forklift.mp4")
    exit()

# Start the dashboard API (http://localhost:5000/api/detections)
start_server()

width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 25

# Create output video
out = cv2.VideoWriter(
    output_path,
    cv2.VideoWriter_fourcc(*"mp4v"),
    fps,
    (width, height)
)

frame_number = 0
worker_ids = set()
forklift_ids = set()

# Pixel-based demo threshold
DANGER_DISTANCE = 150

with open(csv_path, "w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "Frame",
        "Worker_ID",
        "Forklift_ID",
        "Distance_Pixels",
        "Safety_Status"
    ])

    while True:

        frame_start = time.time()

        ret, frame = cap.read()

        if not ret:
            break

        frame_number += 1

        # Detect and track objects
        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=0.10,
            iou=0.45,
            imgsz=960,
            verbose=False
        )

        workers = []
        forklifts = []

        for result in results:

            if result.boxes is None:
                continue

            for box in result.boxes:

                x1, y1, x2, y2 = map(
                    int, box.xyxy[0].tolist()
                )

                class_id = int(box.cls[0])
                confidence = float(box.conf[0])

                class_name = result.names[class_id].lower()

                # Workers need a tracker ID. Forklifts without an ID
                # (low confidence) are kept and given a temporary ID.
                if box.id is not None:
                    track_id = int(box.id[0])
                elif "forklift" in class_name:
                    track_id = 9000 + len(forklifts)
                else:
                    continue

                if class_name == "person":

                    worker_ids.add(track_id)

                    workers.append({
                        "id": track_id,
                        "box": (x1, y1, x2, y2)
                    })

                    color = (0, 255, 0)
                    label = f"Worker ID: {track_id}"

                elif "forklift" in class_name:

                    forklift_ids.add(track_id)

                    forklifts.append({
                        "id": track_id,
                        "box": (x1, y1, x2, y2)
                    })

                    color = (0, 165, 255)
                    label = f"Forklift ID: {track_id}"

                else:
                    continue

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
                    (x1, max(y1 - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    color,
                    2
                )

        # Send this frame's detections to the dashboard
        publish(
            [(w["id"], *w["box"]) for w in workers],
            [(f["id"], *f["box"]) for f in forklifts],
            frame.shape[1],
            frame.shape[0]
        )

        # Calculate worker-forklift distance
        for worker in workers:

            wx1, wy1, wx2, wy2 = worker["box"]

            for forklift in forklifts:

                fx1, fy1, fx2, fy2 = forklift["box"]

                # Minimum gap between bounding boxes
                dx = max(fx1 - wx2, wx1 - fx2, 0)
                dy = max(fy1 - wy2, wy1 - fy2, 0)

                distance = math.sqrt(dx**2 + dy**2)

                if distance <= DANGER_DISTANCE:

                    status = "DANGER"

                    # Red warning line
                    cv2.line(
                        frame,
                        (
                            (wx1 + wx2) // 2,
                            (wy1 + wy2) // 2
                        ),
                        (
                            (fx1 + fx2) // 2,
                            (fy1 + fy2) // 2
                        ),
                        (0, 0, 255),
                        3
                    )

                    cv2.putText(
                        frame,
                        "DANGER: WORKER NEAR FORKLIFT!",
                        (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.9,
                        (0, 0, 255),
                        3
                    )

                else:

                    status = "SAFE"

                writer.writerow([
                    frame_number,
                    worker["id"],
                    forklift["id"],
                    round(distance, 2),
                    status
                ])

                # Display distance
                cv2.putText(
                    frame,
                    f"Distance: {distance:.1f}px",
                    (30, 90),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.65,
                    (255, 255, 255),
                    2
                )

        out.write(frame)

        if frame_number % 50 == 0:
            print("Processed frames:", frame_number)

        # Keep playback close to real time so the 3D view moves naturally
        elapsed = time.time() - frame_start
        time.sleep(max(0, 1.0 / fps - elapsed))

cap.release()
out.release()

print("======================================")
print("STAGE 4 SAFETY MONITORING COMPLETED")
print("Frames:", frame_number)
print("Unique workers:", len(worker_ids))
print("Unique forklifts:", len(forklift_ids))
print("Worker IDs:", sorted(worker_ids))
print("Forklift IDs:", sorted(forklift_ids))
print("Output:", output_path)
print("CSV:", csv_path)
print("======================================")