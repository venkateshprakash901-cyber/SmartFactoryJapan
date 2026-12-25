
import cv2
import os
import csv
from ultralytics import YOLO

# Load YOLO-World
model = YOLO("yolov8s-worldv2.pt")

# Forklift classes
model.set_classes([
    "forklift",
    "industrial forklift truck",
    "warehouse forklift"
])

# File paths
video_path = "uploads/269501.mp4"
output_path = "outputs/forklift_tracking_stage3.mp4"
csv_path = "outputs/forklift_tracking_report.csv"

os.makedirs("outputs", exist_ok=True)

# Open video
cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    print("ERROR: Cannot open forklift video!")
    exit()

width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps = cap.get(cv2.CAP_PROP_FPS)

if fps <= 0:
    fps = 25

out = cv2.VideoWriter(
    output_path,
    cv2.VideoWriter_fourcc(*"mp4v"),
    fps,
    (width, height)
)

frame_number = 0
unique_ids = set()

with open(csv_path, "w", newline="") as file:
    writer = csv.writer(file)

    writer.writerow([
        "Frame",
        "Forklift_ID",
        "Confidence",
        "X1", "Y1", "X2", "Y2"
    ])

    while True:
        ret, frame = cap.read()

        if not ret:
            break

        frame_number += 1

        results = model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            conf=0.05,
            iou=0.45,
            imgsz=960,
            verbose=False
        )

        for result in results:

            if result.boxes is None:
                continue

            if result.boxes.id is None:
                continue

            boxes = result.boxes

            for box in boxes:

                x1, y1, x2, y2 = map(
                    int, box.xyxy[0].tolist()
                )

                track_id = int(box.id[0])
                confidence = float(box.conf[0])

                unique_ids.add(track_id)

                label = f"Forklift ID: {track_id}"

                # Draw tracking box
                cv2.rectangle(
                    frame,
                    (x1, y1),
                    (x2, y2),
                    (0, 165, 255),
                    3
                )

                cv2.putText(
                    frame,
                    label,
                    (x1, max(y1 - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 165, 255),
                    2
                )

                writer.writerow([
                    frame_number,
                    track_id,
                    round(confidence, 3),
                    x1, y1, x2, y2
                ])

        out.write(frame)

        if frame_number % 50 == 0:
            print("Processed frames:", frame_number)

cap.release()
out.release()

print("====================================")
print("STAGE 3 - FORKLIFT TRACKING COMPLETE")
print("Frames processed:", frame_number)
print("Unique tracking IDs:", len(unique_ids))
print("Tracking IDs:", sorted(unique_ids))
print("Output video:", output_path)
print("CSV report:", csv_path)
print("====================================")
