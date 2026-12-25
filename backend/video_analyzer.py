
import cv2
import time
import argparse
from collections import Counter
from ultralytics import YOLO


class SmartFactoryVideoAnalyzer:

    def __init__(self, model_path="yolo11n.pt"):

        print("\n===================================")
        print("     SMART FACTORY JAPAN AI")
        print("===================================")

        print("Loading YOLO AI Model...")

        self.model = YOLO(model_path)

        self.total_frames = 0
        self.total_detections = 0
        self.object_counts = Counter()

        self.start_time = time.time()

        print("AI Model Loaded Successfully!")

    # --------------------------------
    # Process video frames
    # --------------------------------

    def analyze_frame(self, frame):

        results = self.model.track(
            source=frame,
            persist=True,
            conf=0.40,
            verbose=False
        )

        annotated_frame = results[0].plot()

        detections = []

        for box in results[0].boxes:

            class_id = int(box.cls[0])

            class_name = self.model.names[class_id]

            confidence = float(box.conf[0])

            tracking_id = None

            if box.id is not None:
                tracking_id = int(box.id[0])

            detections.append({
                "object": class_name,
                "confidence": round(confidence, 2),
                "tracking_id": tracking_id
            })

        self.total_frames += 1
        self.total_detections += len(detections)

        return annotated_frame, detections

    # --------------------------------
    # Process video or webcam
    # --------------------------------

    def run(self, source):

        if source == "webcam":
            cap = cv2.VideoCapture(0)
        else:
            cap = cv2.VideoCapture(source)

        if not cap.isOpened():

            print("ERROR: Unable to open video source!")
            return

        fps = cap.get(cv2.CAP_PROP_FPS)

        if fps <= 0:
            fps = 30

        print("\nVideo Analysis Started!")
        print("Press Q to stop analysis.")

        while True:

            success, frame = cap.read()

            if not success:
                print("Video processing completed.")
                break

            output_frame, detections = self.analyze_frame(frame)

            # Count detections in the current frame
            frame_counts = Counter(
                item["object"] for item in detections
            )

            # Display current statistics
            y = 30

            cv2.putText(
                output_frame,
                "SMART FACTORY JAPAN",
                (20, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 0),
                2
            )

            y += 35

            for object_name, count in frame_counts.items():

                cv2.putText(
                    output_frame,
                    f"{object_name}: {count}",
                    (20, y),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 0),
                    2
                )

                y += 30

            cv2.imshow(
                "Smart Factory Japan - Video Analysis",
                output_frame
            )

            if cv2.waitKey(1) & 0xFF == ord("q"):
                print("Analysis stopped by user.")
                break

        cap.release()
        cv2.destroyAllWindows()

        self.show_report()

    # --------------------------------
    # Display analysis report
    # --------------------------------

    def show_report(self):

        elapsed = time.time() - self.start_time

        print("\n===================================")
        print("       FACTORY ANALYSIS REPORT")
        print("===================================")

        print("Total Frames Processed:", self.total_frames)

        print("Total Object Detections:", self.total_detections)

        print("Processing Time:", round(elapsed, 2), "seconds")

        if elapsed > 0:

            print(
                "Average Processing FPS:",
                round(self.total_frames / elapsed, 2)
            )

        print("===================================")


# --------------------------------
# Main program
# --------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--source",
        default="webcam",
        help="Enter webcam or video file path"
    )

    args = parser.parse_args()

    analyzer = SmartFactoryVideoAnalyzer()

    analyzer.run(args.source)
