
import cv2
from ultralytics import YOLO

# Load YOLO model
model = YOLO("yolo11n.pt")

# Open laptop webcam
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("Camera connection failed!")
    exit()

print("SmartFactoryJapan AI Camera Started!")
print("Press Q to exit")

while True:

    ret, frame = cap.read()

    if not ret:
        print("Cannot receive camera frame")
        break

    # Run YOLO detection
    results = model.predict(
        source=frame,
        conf=0.40,
        verbose=False
    )

    # Draw detection boxes
    annotated_frame = results[0].plot()

    # Display live AI detection
    cv2.imshow(
        "SmartFactoryJapan - AI Live Monitoring",
        annotated_frame
    )

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()

print("AI Camera Stopped")
