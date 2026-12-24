
import serial
import time
from datetime import datetime

PORT = "COM14"
BAUD_RATE = 9600
MAX_ATTEMPTS = 15

arduino = None

for attempt in range(MAX_ATTEMPTS):
    try:
        print(f"Connecting to Arduino... ({attempt + 1}/{MAX_ATTEMPTS})")
        arduino = serial.Serial(PORT, BAUD_RATE, timeout=2)
        break
    except serial.SerialException:
        time.sleep(2)

if arduino is None:
    print("Could not connect to Arduino. Check USB and COM9.")
    input("Press Enter to exit...")
else:
    try:
        time.sleep(2)  # Arduino resets when serial connects

        now = datetime.now().strftime("%H:%M:%S")
        arduino.write((now + "\n").encode())
        arduino.flush()

        print("Clock synchronized:", now)

        time.sleep(1)
        arduino.close()

        print("Synchronization complete.")

    except Exception as e:
        print("Error:", e)
        if arduino.is_open:
            arduino.close()

    input("Press Enter to exit...")
