
import cv2
import csv
import os
import argparse
from datetime import datetime
from collections import Counter

from ultralytics import YOLO
from huggingface_hub import hf_hub_download


# ==========================================
# SMART FACTORY JAPAN AI
# WORKER SAFETY MONITORING SYSTEM
# ==========================================

MODEL_REPO = "iaac-maai/2627-t1-aim1-example-ppe-detector"
MODEL_FILE = "model.pt"

CONFIDENCE = 0.25

SAFETY_CLASSES = {
    "hardhat": "helmet",
    "no-hardhat": "no_helmet",
    "safety vest": "vest",
    "no-safety vest": "no_vest",
    "person": "person",
    "mask": "mask",
    "no-mask": "no_mask"
}

GREEN = (0, 200, 0)
RED = (0, 0, 255)
BLUE = (255, 150, 0)
WHITE = (255, 255, 255)


# STEP 1: LOAD PPE MODEL
def load_safety_model():

    print("\n===================================")
    print(" SMART FACTORY JAPAN AI")
    print(" WORKER SAFETY MONITORING")
    print("===================================")

    print("\nDownloading / Loading PPE model...")

    model_path = hf_hub_download(
        repo_id=MODEL_REPO,
        filename=MODEL_FILE
    )

    model = YOLO(model_path)

    print("PPE Model Loaded Successfully!")

    print("Detected model classes:", model.names)

    return model


# STEP 2: CLASSIFY OBJECTS
def get_category(class_name):

    normalized = class_name.lower().strip()

    return SAFETY_CLASSES.get(normalized, "other")


# STEP 3: ANALYZE VIDEO
def analyze_video(video_path, output_dir):

    if not os.path.isfile(video_path):

        print("\nERROR: Video file not found!")
        print("Path:", video_path)
        return

    model = load_safety_model()

    os.makedirs(output_dir, exist_ok=True)

    cap = cv2.VideoCapture(video_path)

    if not cap.isOpened():

        print("\nERROR: Unable to open video!")
        return

    fps = cap.get(cv2.CAP_PROP_FPS)

    if fps <= 0:
        fps = 25.0

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_video = os.path.join(
        output_dir,
        f"safety_report_{timestamp}.mp4"
    )

    output_csv = os.path.join(
        output_dir,
        f"safety_events_{timestamp}.csv"
    )

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")

    writer = cv2.VideoWriter(
        output_video,
        fourcc,
        fps,
        (width, height)
    )

    if not writer.isOpened():

        print("ERROR: Unable to create output video!")

        cap.release()
        return

    totals = Counter()
    frame_number = 0

    print("\nStarting Safety Analysis...")
    print("Input:", video_path)
    print("Total Frames:", total_frames)

    try:

        with open(output_csv, "w", newline="") as csv_file:

            csv_writer = csv.writer(csv_file)

            csv_writer.writerow([
                "Frame",
                "Time_Seconds",
                "Persons",
                "Helmets",
                "Missing_Helmets",
                "Safety_Vests",
                "Missing_Vests",
                "Masks",
                "Missing_Masks"
            ])

            while True:

                success, frame = cap.read()

                if not success:
                    break

                frame_number += 1

                results = model.predict(
                    frame,
                    conf=CONFIDENCE,
                    verbose=False
                )

                frame_counts = Counter()

                for box in results[0].boxes:

                    class_id = int(box.cls[0].item())

                    confidence = float(box.conf[0].item())

                    class_name = model.names[class_id]

                    category = get_category(class_name)

                    frame_counts[category] += 1
                    totals[category] += 1

                    x1, y1, x2, y2 = map(
                        int,
                        box.xyxy[0].tolist()
                    )

                    if category in [
                        "no_helmet",
                        "no_vest",
                        "no_mask"
                    ]:

                        color = RED

                    elif category in [
                        "helmet",
                        "vest",
                        "mask"
                    ]:

                        color = GREEN

                    elif category == "person":

                        color = BLUE

                    else:

                        color = WHITE

                    label = f"{class_name} {confidence:.2f}"

                    cv2.rectangle(
                        frame,
                        (x1, y1),
                        (x2, y2),
                        color,
                        2
                    )

                    cv2.putText(
                        frame,
                        label,
                        (x1, max(y1 - 10, 20)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        color,
                        2
                    )

                # SAFETY INFORMATION PANEL

                cv2.rectangle(
                    frame,
                    (10, 10),
                    (470, 175),
                    (30, 30, 30),
                    -1
                )

                cv2.putText(
                    frame,
                    "SMART FACTORY JAPAN AI",
                    (20, 38),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    WHITE,
                    2
                )

                cv2.putText(
                    frame,
                    f"Workers: {frame_counts['person']}",
                    (20, 70),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    BLUE,
                    2
                )

                cv2.putText(
                    frame,
                    f"Missing Helmets: {frame_counts['no_helmet']}",
                    (20, 105),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    RED,
                    2
                )

                cv2.putText(
                    frame,
                    f"Missing Vests: {frame_counts['no_vest']}",
                    (20, 140),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    RED,
                    2
                )

                writer.write(frame)

                elapsed_seconds = frame_number / fps

                csv_writer.writerow([
                    frame_number,
                    round(elapsed_seconds, 2),
                    frame_counts["person"],
                    frame_counts["helmet"],
                    frame_counts["no_helmet"],
                    frame_counts["vest"],
                    frame_counts["no_vest"],
                    frame_counts["mask"],
                    frame_counts["no_mask"]
                ])

                if frame_number % 50 == 0:

                    print(
                        f"Processed {frame_number}/{total_frames} frames"
                    )

    finally:

        cap.release()
        writer.release()

    print("\n===================================")
    print(" SAFETY ANALYSIS COMPLETED")
    print("===================================")

    print("\nTOTAL DETECTION EVENTS")

    print("Persons:", totals["person"])
    print("Helmets:", totals["helmet"])
    print("Missing Helmets:", totals["no_helmet"])
    print("Safety Vests:", totals["vest"])
    print("Missing Vests:", totals["no_vest"])
    print("Masks:", totals["mask"])
    print("Missing Masks:", totals["no_mask"])

    print("\nOUTPUT FILES")

    print("Video:", output_video)
    print("CSV:", output_csv)

    print("\nCounts represent detections across frames,")
    print("not unique workers or confirmed violations.")


# STEP 4: MAIN PROGRAM
if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="SmartFactoryJapan Safety Analyzer"
    )

    parser.add_argument(
        "--source",
        required=True,
        help="Factory video path"
    )

    parser.add_argument(
        "--output",
        default="outputs",
        help="Output folder"
    )

    args = parser.parse_args()

    analyze_video(
        args.source,
        args.output
    )
