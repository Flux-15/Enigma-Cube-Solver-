# Enigma Cube Solver 

A complete hardware and software solution for a physical 4-arm Rubik's Cube solving robot! 
This project leverages computer vision to scan a scrambled Rubik's Cube, computes the optimal sequence of moves using the famous **Kociemba** algorithm, and physically solves the cube by communicating with a custom-built 4-arm robotic solver over an ESP32 microcontroller. 

By having 4 static arms mapped to 4 faces of the cube (Front, Right, Back, Left), the robot is cleverly programmed to rotate the entire cube around to also access the Top and Bottom faces, allowing it to solve the puzzle using only 8 servo motors.

---

## Overview
- **Vision & Logic (Python Application)**: An interactive desktop UI built with Tkinter. It manages camera color calibration, face scanning via OpenCV, solving calculations, and Serial USB communication.
- **Microcontroller Firmware (C++ / ESP32)**: Driven by an ESP32 or compatible Arduino board, it takes incoming serial instructions and smoothly drives an Adafruit 16-channel PWM servo driver (PCA9685).
- **Physical Build (3D CAD)**: Uses a FreeCAD-designed base, rack-and-pinion transmission mechanisms, and a clamping claw to securely grasp and rotate the cube faces.

> **Hardware Credits**: The incredible ingenuity behind the 4-arm 3D printed mechanical assembly used in this project is credited to **[EmanGM's Arduino-RubikSolver](https://github.com/EmanGM/Arduino-RubikSolver)**.

---

## Detailed Documentation

For an in-depth understanding, hardware assembly, and theoretical derivations, please refer to the following comprehensive PDF guides included in this repository:

1. **[Components and Resources List](./Components_and_Resources.pdf)**
   - Complete inventory detailing the 3D printed parts (requiring 4 sets for the 4 arms), electronics (ESP32, PCA9685, 8x Servos), and Python/Arduino environment prerequisites.
2. **[Pin Configuration & Hardware Wiring Guide](./Pin_Configuration.pdf)**
   - Step-by-step documentation on wiring the I2C connections between the ESP32 and PCA9685, managing external 5V power safely, and mapping the 8 servos to specific channels corresponding to the Front, Right, Back, and Left faces.
3. **[Mathematical and Logical Foundations](./Mathematical_and_Logical_Foundations.pdf)**
   - Extremely detailed explanations covering Kociemba's Two-Phase Reduction Algorithm, the Inverse Kinematics used to bypass a Z-axis manipulator, and OpenCV HSV color space transformations.
  
   - **Hardware Credits**: The incredible ingenuity behind the 4-arm 3D printed mechanical assembly used in this project is credited to **[EmanGM's Arduino-RubikSolver](https://github.com/EmanGM/Arduino-RubikSolver)**.

---

## Software Setup

### ESP32 Firmware
1. Open `ESP_logic/code.ino` in the Arduino IDE.
2. Go to **Library Manager** and install `Adafruit PWM Servo Driver Library`.
3. Select your ESP32/Arduino board and the correct COM port.
4. Verify and Upload the code.

### Python Application
Ensure you have Python 3.8+ installed. It is recommended to use a virtual environment (`venv`).

1. **Install OS Dependencies (Linux Only)**:
   If you are on Ubuntu/Debian, you might need Tkinter:
   ```bash
   sudo apt-get install python3-tk
   ```

2. **Install Python Packages**:
   Install the required libraries to run the Python vision UI.
   ```bash
   pip install opencv-python numpy Pillow pyserial kociemba
   ```

---

## How to Run the Solver!

1. **Start the Software**:
   Connect your webcam and the ESP32 to your computer via USB. Run the Desktop application:
   ```bash
   python API.py
   ```
2. **Connect to the Robot**:
   - In the right-hand panel under "Robot Connection", select the COM port corresponding to your ESP32.
   - Click **Connect**. You should see "Connected" on the UI.
3. **Scan the Cube**:
   - Click the **Scan with Camera** button.
   - You will first need to perform a brief calibration using the center pieces of all 6 faces. Show the center color to the bounding box and press **'c'**.
   - After calibration, show each face of the mixed cube to the camera in the requested order (U, L, F, R, B, D).
   - Click **Apply to Solver** when done.
4. **Solve & Send**:
   - Click **Solve & Send to Robot**.
   - Watch the magic! The Kociemba algorithm will quickly deduce the absolute shortest path to solve the cube, and the instructions will be streamed gracefully to your physical robot.

---

### Additional Notes & Debugging
- If the serial port does not connect, make sure your user has dialout privileges on Linux (`sudo usermod -a -G dialout $USER`).
- If you need to manually tweak or test individual servo movement, you can use the Arduino Serial Monitor (Baud `115200`). Commands like `TEST,2` will manually swing the Right Base servo to test ranges!
- `CAL,<servo_idx>,<angle>` can also be used via serial to re-zero or calibrate specific servo positions directly.
