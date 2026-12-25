
import cv2

# Step 1: Connect laptop webcam
cap = cv2.VideoCapture(0)

# Step 2: Check camera connection
if not cap.isOpened():
    print("ERROR: Camera not detected!")
    exit()

print("SmartFactoryJapan Webcam Connected!")
print("Press Q to close the camera")

# Step 3: Capture live video
while True:

    ret, frame = cap.read()

    if not ret:
        print("Unable to capture video")
        break

    # Step 4: Display live footage
    cv2.imshow("SmartFactoryJapan - LIVE CCTV", frame)

    # Step 5: Press Q to exit
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Step 6: Release camera
cap.release()
cv2.destroyAllWindows()

print("Camera Disconnected")
