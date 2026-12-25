
import cv2
from ultralytics import YOLO

# Load YOLO model
model = YOLO("yolo11n.pt")

# Open laptop webcam
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

if not cap.isOpened():
    print("ERROR: Camera not connected!")
    exit()

# Store unique worker IDs
tracked_ids = set()

print("SmartFactoryJapan Worker Tracking Started!")
print("Press Q to exit")

while True:

    ret, frame = cap.read()

    if not ret:
        print("Camera frame unavailable!")
        break

    # Track only persons (class ID 0)
    results = model.track(
        frame,
        persist=True,
        tracker="bytetrack.yaml",
        classes=[0],
        conf=0.40,
        verbose=False
    )

    result = results[0]

    # Draw bounding boxes and IDs
    annotated_frame = result.plot()

    # Get worker tracking IDs
    if result.boxes is not None and result.boxes.id is not None:

        ids = result.boxes.id.int().cpu().tolist()

        for worker_id in ids:
            tracked_ids.add(worker_id)

    # Display tracking statistics
    cv2.putText(
        annotated_frame,
        f"Unique Workers: {len(tracked_ids)}",
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (0, 255, 0),
        2
    )

    cv2.imshow(
        "SmartFactoryJapan - Worker Tracking",
        annotated_frame
    )

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()

print("Tracking completed!")
print("Unique worker IDs:", tracked_ids)
