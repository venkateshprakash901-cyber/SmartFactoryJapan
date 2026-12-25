
import cv2
from pathlib import Path
from ultralytics import YOLO

# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent

VIDEO_PATH = BASE_DIR / "uploads" / "factory_test.mp4"
OUTPUT_DIR = BASE_DIR / "outputs" / "forklift_prompt_tests"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

if not VIDEO_PATH.exists():
    print("ERROR: Video not found:", VIDEO_PATH)
    raise SystemExit

# Load model
print("Loading YOLO-World...")
model = YOLO("yolov8s-world.pt")

# Test different forklift descriptions
prompts = [
    "forklift",
    "forklift truck",
    "industrial forklift",
    "fork lift truck",
    "warehouse forklift",
    "industrial vehicle"
]

model.set_classes(prompts)

print("Prompts:", prompts)

# Open video
cap = cv2.VideoCapture(str(VIDEO_PATH))

if not cap.isOpened():
    print("ERROR: Cannot open video")
    raise SystemExit

total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

# Select five frames across the video
frame_positions = [
    int(total_frames * 0.10),
    int(total_frames * 0.30),
    int(total_frames * 0.50),
    int(total_frames * 0.70),
    int(total_frames * 0.90)
]

total_detections = 0

for frame_number in frame_positions:

    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

    success, frame = cap.read()

    if not success:
        print("Could not read frame:", frame_number)
        continue

    print("\nTesting frame:", frame_number)

    results = model.predict(
        source=frame,
        conf=0.10,
        imgsz=960,
        verbose=False
    )

    result = results[0]
    annotated = frame.copy()

    if result.boxes is not None:

        for i in range(len(result.boxes)):

            box = result.boxes[i]

            class_id = int(box.cls[0].item())
            confidence = float(box.conf[0].item())

            label = result.names[class_id]

            x1, y1, x2, y2 = map(
                int,
                box.xyxy[0].cpu().tolist()
            )

            total_detections += 1

            print(
                f"Detected: {label} | "
                f"Confidence: {confidence:.3f}"
            )

            cv2.rectangle(
                annotated,
                (x1, y1),
                (x2, y2),
                (0, 165, 255),
                3
            )

            cv2.putText(
                annotated,
                f"{label} {confidence:.2f}",
                (x1, max(y1 - 10, 25)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 165, 255),
                2
            )

    else:
        print("No forklift candidate detected.")

    output_path = OUTPUT_DIR / f"frame_{frame_number}.jpg"

    cv2.imwrite(str(output_path), annotated)

    print("Saved:", output_path)

cap.release()

print("\n================================")
print("FORKLIFT PROMPT TEST REPORT")
print("================================")
print("Frames tested:", len(frame_positions))
print("Total candidate detections:", total_detections)
print("Images saved:", OUTPUT_DIR)
print("Prompt test completed!")
