
import cv2
import csv
import os
import time
import math
from datetime import datetime
from ultralytics import YOLO

from api_server import start_server, publish


# -------------------------------
# CONFIGURATION
# -------------------------------

MODEL_PATH = "yolov8s-worldv2.pt"
CAMERA_INDEX = 0
DANGER_DISTANCE = 150

os.makedirs("outputs", exist_ok=True)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
CSV_PATH = f"outputs/live_safety_{timestamp}.csv"


# -------------------------------
# LOAD AI MODEL
# -------------------------------

print("Loading YOLO-World model...")

model = YOLO(MODEL_PATH)

model.set_classes([
    "person",
    "forklift",
    "industrial forklift truck",
    "warehouse forklift"
])

print("AI model loaded successfully.")


# -------------------------------
# START DASHBOARD API
# -------------------------------

print("Starting dashboard API...")
start_server()

time.sleep(2)


# -------------------------------
# OPEN WEBCAM
# -------------------------------

cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

if not cap.isOpened():
    print("ERROR: Webcam could not be opened.")
    exit()

print("Webcam started.")
print("Press Q to stop.")


# -------------------------------
# CSV REPORT
# -------------------------------

csv_file = open(CSV_PATH, "w", newline="", encoding="utf-8")

writer = csv.writer(csv_file)

writer.writerow([
    "Time",
    "Worker_ID",
    "Forklift_ID",
    "Distance_Pixels",
    "Safety_Status"
])


# -------------------------------
# TRACKING DATA
# -------------------------------

worker_ids = set()
forklift_ids = set()

frame_number = 0
danger_count = 0


# -------------------------------
# MAIN LIVE DETECTION LOOP
# -------------------------------

try:

    while True:

        ret, frame = cap.read()

        if not ret:
            print("Camera frame not received.")
            break

        frame_number += 1

        height, width = frame.shape[:2]

        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=0.15,
            iou=0.45,
            imgsz=640,
            verbose=False
        )

        workers = []
        forklifts = []

        # -------------------------------
        # DETECTION
        # -------------------------------

        for result in results:

            if result.boxes is None:
                continue

            for box in result.boxes:

                if box.id is None:
                    continue

                track_id = int(box.id[0])

                class_id = int(box.cls[0])
                confidence = float(box.conf[0])

                class_name = result.names[class_id].lower()

                x1, y1, x2, y2 = map(
                    int,
                    box.xyxy[0].tolist()
                )

                if class_name == "person":

                    worker_ids.add(track_id)

                    workers.append({
                        "id": track_id,
                        "box": (x1, y1, x2, y2),
                        "confidence": confidence
                    })

                elif "forklift" in class_name:

                    forklift_ids.add(track_id)

                    forklifts.append({
                        "id": track_id,
                        "box": (x1, y1, x2, y2),
                        "confidence": confidence
                    })

        # -------------------------------
        # SEND DATA TO DASHBOARD
        # -------------------------------

        publish(
            [
                (w["id"], *w["box"])
                for w in workers
            ],
            [
                (f["id"], *f["box"])
                for f in forklifts
            ],
            width,
            height
        )

        # -------------------------------
        # DRAW WORKERS
        # -------------------------------

        for worker in workers:

            x1, y1, x2, y2 = worker["box"]

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 255, 0),
                2
            )

            cv2.putText(
                frame,
                f"Worker ID: {worker['id']}",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0),
                2
            )

        # -------------------------------
        # DRAW FORKLIFTS
        # -------------------------------

        for forklift in forklifts:

            x1, y1, x2, y2 = forklift["box"]

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (255, 0, 0),
                2
            )

            cv2.putText(
                frame,
                f"Forklift ID: {forklift['id']}",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 0, 0),
                2
            )

        # -------------------------------
        # WORKER-FORKLIFT SAFETY CHECK
        # -------------------------------

        for worker in workers:

            wx1, wy1, wx2, wy2 = worker["box"]

            for forklift in forklifts:

                fx1, fy1, fx2, fy2 = forklift["box"]

                dx = max(fx1 - wx2, wx1 - fx2, 0)
                dy = max(fy1 - wy2, wy1 - fy2, 0)

                distance = math.sqrt(dx ** 2 + dy ** 2)

                if distance <= DANGER_DISTANCE:

                    status = "DANGER"
                    danger_count += 1
                    color = (0, 0, 255)

                else:

                    status = "SAFE"
                    color = (0, 255, 0)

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
                    color,
                    2
                )

                cv2.putText(
                    frame,
                    f"{status}: {distance:.0f}px",
                    (wx1, min(wy2 + 25, height - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    color,
                    2
                )

                writer.writerow([
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    worker["id"],
                    forklift["id"],
                    round(distance, 2),
                    status
                ])

        # -------------------------------
        # DASHBOARD INFORMATION
        # -------------------------------

        cv2.putText(
            frame,
            f"Workers: {len(workers)}",
            (20, 35),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Forklifts: {len(forklifts)}",
            (20, 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 0, 0),
            2
        )

        cv2.putText(
            frame,
            f"Frame: {frame_number}",
            (20, 105),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2
        )

        cv2.imshow(
            "SmartFactoryJapan - Live Safety Monitoring",
            frame
        )

        if frame_number % 30 == 0:
            csv_file.flush()

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

finally:

    cap.release()
    csv_file.close()
    cv2.destroyAllWindows()

    print("\nSmartFactoryJapan monitoring stopped.")
    print("Total frames:", frame_number)
    print("Unique worker tracking IDs:", len(worker_ids))
    print("Unique forklift tracking IDs:", len(forklift_ids))
    print("Danger detections:", danger_count)
    print("CSV report:", CSV_PATH)
