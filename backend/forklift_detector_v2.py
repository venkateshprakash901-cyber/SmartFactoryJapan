
import cv2
import os
from ultralytics import YOLO

# Load YOLO-World model
model = YOLO("yolov8s-worldv2.pt")

# Define forklift classes
model.set_classes([
    "forklift",
    "industrial forklift truck",
    "warehouse forklift"
])

# Input video
video_path = "uploads/269501.mp4"

# Output video
output_path = "outputs/forklift_detection_v2.mp4"

os.makedirs("outputs", exist_ok=True)

cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    print("ERROR: Cannot open forklift video!")
    print("Check whether uploads/269501.mp4 exists.")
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
total_detections = 0

while True:
    ret, frame = cap.read()

    if not ret:
        break

    frame_number += 1

    results = model.predict(
        frame,
        conf=0.05,
        iou=0.45,
        imgsz=960,
        verbose=False
    )

    for result in results:
        for box in result.boxes:

            x1, y1, x2, y2 = map(
                int, box.xyxy[0].tolist()
            )

            confidence = float(box.conf[0])
            total_detections += 1

            label = f"Forklift {confidence:.2f}"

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

    out.write(frame)

    if frame_number % 50 == 0:
        print("Processed frames:", frame_number)

cap.release()
out.release()

print("================================")
print("FORKLIFT DETECTION COMPLETED")
print("Frames:", frame_number)
print("Detections:", total_detections)
print("Output:", output_path)
print("================================")
