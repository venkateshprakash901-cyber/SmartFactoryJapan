
import cv2
import numpy as np
import json
from pathlib import Path

# ==========================================
# SMARTFACTORYJAPAN
# RESTRICTED ZONE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent.parent

VIDEO_PATH = BASE_DIR / "uploads" / "factory_test.mp4"
ZONE_PATH = BASE_DIR / "restricted_zones.json"

points = []


# ==========================================
# MOUSE CALLBACK
# ==========================================

def mouse_callback(event, x, y, flags, param):

    global points

    if event == cv2.EVENT_LBUTTONDOWN:
        points.append([x, y])
        print(f"Point added: {x}, {y}")


# ==========================================
# OPEN VIDEO
# ==========================================

cap = cv2.VideoCapture(str(VIDEO_PATH))

if not cap.isOpened():
    print("ERROR: Cannot open video!")
    print("Check uploads/factory_test.mp4")
    raise SystemExit

ret, frame = cap.read()

if not ret:
    print("ERROR: Cannot read video!")
    cap.release()
    raise SystemExit

height, width = frame.shape[:2]

print("\n================================")
print("SMARTFACTORYJAPAN")
print("RESTRICTED ZONE SETUP")
print("================================")

print(f"Resolution: {width} x {height}")


# ==========================================
# CREATE VIDEO WINDOW
# ==========================================

WINDOW_NAME = "SmartFactoryJapan - Restricted Zone"

cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

# Resize window to fit screen
cv2.resizeWindow(WINDOW_NAME, 1280, 720)

cv2.setMouseCallback(WINDOW_NAME, mouse_callback)

print("\nCONTROLS")
print("LEFT CLICK = Add point")
print("S = Save restricted zone")
print("R = Reset points")
print("Q = Exit")


# ==========================================
# MAIN LOOP
# ==========================================

while True:

    display = frame.copy()

    # Draw points
    for point in points:

        cv2.circle(
            display,
            tuple(point),
            8,
            (0, 255, 255),
            -1
        )

    # Draw polygon boundary
    if len(points) >= 2:

        polygon = np.array(points, dtype=np.int32)

        cv2.polylines(
            display,
            [polygon],
            False,
            (0, 255, 255),
            3
        )

    # Fill restricted zone
    if len(points) >= 3:

        polygon = np.array(points, dtype=np.int32)

        overlay = display.copy()

        cv2.fillPoly(
            overlay,
            [polygon],
            (0, 0, 255)
        )

        display = cv2.addWeighted(
            overlay,
            0.30,
            display,
            0.70,
            0
        )

        cv2.polylines(
            display,
            [polygon],
            True,
            (0, 0, 255),
            3
        )

        cv2.putText(
            display,
            "RESTRICTED ZONE",
            tuple(points[0]),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 255),
            2
        )

    # Instructions
    cv2.putText(
        display,
        "CLICK: Add Points | S: Save | R: Reset | Q: Quit",
        (20, 35),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2
    )

    cv2.imshow(WINDOW_NAME, display)

    key = cv2.waitKey(30) & 0xFF

    # SAVE
    if key == ord('s'):

        if len(points) < 3:
            print("ERROR: Select at least 3 points!")
            continue

        zone_data = {
            "zone_name": "Restricted Zone A",
            "zone_type": "restricted",
            "points": points,
            "video_width": width,
            "video_height": height
        }

        with open(ZONE_PATH, "w") as file:
            json.dump(zone_data, file, indent=4)

        print("\nSUCCESS!")
        print("Restricted zone saved!")
        print(f"Location: {ZONE_PATH}")

        break

    # RESET
    elif key == ord('r'):

        points.clear()
        print("Polygon reset!")

    # EXIT
    elif key == ord('q'):

        print("Configuration cancelled.")
        break


# ==========================================
# RELEASE RESOURCES
# ==========================================

cap.release()
cv2.destroyAllWindows()

print("\nRestricted Zone Setup Finished.")
