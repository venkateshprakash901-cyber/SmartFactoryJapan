
import cv2
from ultralytics import YOLO

model = YOLO("yolov8s-worldv2.pt")

model.set_classes([
    "forklift",
    "industrial forklift",
    "forklift truck",
    "warehouse forklift",
    "powered industrial truck",
    "pallet truck"
])

video_path = "uploads/worker_forklift.mp4"

cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    print("ERROR: Cannot open video")
    exit()

frame_number = 0
total_detections = 0

while True:

    ret, frame = cap.read()

    if not ret:
        break

    frame_number += 1

    # Test every 5th frame
    if frame_number % 5 != 0:
        continue

    results = model.predict(
        frame,
        conf=0.03,
        imgsz=1280,
        verbose=False
    )

    for result in results:

        for box in result.boxes:

            x1, y1, x2, y2 = map(
                int, box.xyxy[0].tolist()
            )

            confidence = float(box.conf[0])
            class_id = int(box.cls[0])

            class_name = result.names[class_id]

            total_detections += 1

            print(
                f"Frame {frame_number}: "
                f"{class_name} "
                f"Confidence: {confidence:.3f}"
            )

            cv2.rectangle(
                frame,
                (x1, y1),
                (x2, y2),
                (0, 165, 255),
                3
            )

            cv2.putText(
                frame,
                f"{class_name} {confidence:.2f}",
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 165, 255),
                2
            )

    cv2.imwrite(
        "outputs/forklift_test_frame.jpg",
        frame
    )

cap.release()

print("==============================")
print("FORKLIFT DIAGNOSTIC COMPLETED")
print("Frames:", frame_number)
print("Detections:", total_detections)
print("Image: outputs/forklift_test_frame.jpg")
print("==============================")
