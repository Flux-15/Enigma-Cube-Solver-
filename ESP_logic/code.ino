#include <Wire.h>
#include <Adafruit_PWMServoDriver.h>

// =====================================================
// 4-ARM RUBIK'S CUBE ROBOT
// - 4 arms on R, G, B, O faces (Red, Green, Blue, Orange)
// - Each arm: Base servo (forward/back) + Face servo (rotate 90°)
// - White (U) & Yellow (D): retract parallel arms, rotate perpendicular arms, engage
// =====================================================

Adafruit_PWMServoDriver pwm = Adafruit_PWMServoDriver(0x40);

const int PWM_FREQ = 50;
const int PWM_STEPS = 4096;
const int PULSE_MIN = 500;
const int PULSE_MAX = 2500;

long microsecondsToTicks(long microseconds) {
  float period = 1000000.0 / PWM_FREQ;
  float ticks = (microseconds / period) * PWM_STEPS;
  return (long)ticks;
}

int angleToTick(int angle) {
  if (angle < 0) angle = 0;
  if (angle > 180) angle = 180;
  long pulse = map(angle, 0, 180, PULSE_MIN, PULSE_MAX);
  return (int)microsecondsToTicks(pulse);
}

// =====================================================
// SERVO CONFIGURATION
// =====================================================
// PCA9685 channels (8-15) mapped to servos
// Arm arrangement: Front=Green, Right=Red, Back=Blue, Left=Orange

enum ServoIndex {
  FRONT_BASE = 0,   // Green arm base (channel 8)
  FRONT_FACE = 1,   // Green face rotate (channel 9)
  RIGHT_BASE = 2,   // Red arm base (channel 10)
  RIGHT_FACE = 3,   // Red face rotate (channel 11)
  BACK_BASE = 4,    // Blue arm base (channel 12)
  BACK_FACE = 5,    // Blue face rotate (channel 13)
  LEFT_BASE = 6,    // Orange arm base (channel 14)
  LEFT_FACE = 7     // Orange face rotate (channel 15)
};

const uint8_t servoPcaChannels[8] = { 8, 9, 10, 11, 12, 13, 14, 15 };

// Servo positions
const int BASE_BACK = 0;      // Base servo retracted position
const int BASE_FORWARD = 90;  // Base servo engaged position
const int FACE_HOME = 90;     // Face servo neutral position
const int FACE_CW = 0;        // Face servo clockwise 90°
const int FACE_CCW = 180;     // Face servo counter-clockwise 90°

// Current angles for all 8 servos
int currentAngles[8] = {0, 90, 0, 90, 0, 90, 0, 90}; // Bases at 0, Faces at 90

// Home positions (bases retracted, faces neutral)
int homeAngles[8] = {0, 90, 0, 90, 0, 90, 0, 90};

// Movement timing
const int STEP_DELAY_MS = 10;
const int SWEEP_STEPS = 25;
const int MOVE_DELAY_MS = 400;  // Delay between move steps

String inputBuffer = "";

// =====================================================
// SERVO CONTROL FUNCTIONS
// =====================================================

void writeServoImmediate(int idx, int angle) {
  if (idx < 0 || idx >= 8) return;
  uint8_t ch = servoPcaChannels[idx];
  int tick = angleToTick(angle);
  pwm.setPWM(ch, 0, tick);
}

void sweepServoTo(int idx, int targetAngle) {
  if (idx < 0 || idx >= 8) return;
  
  if (targetAngle < 0) targetAngle = 0;
  if (targetAngle > 180) targetAngle = 180;
  
  int start = currentAngles[idx];
  int diff = targetAngle - start;
  
  if (diff == 0) return;
  
  for (int step = 1; step <= SWEEP_STEPS; ++step) {
    float frac = (float)step / (float)SWEEP_STEPS;
    int ang = start + (int)round(diff * frac);
    writeServoImmediate(idx, ang);
    delay(STEP_DELAY_MS);
  }
  currentAngles[idx] = targetAngle;
}

void sweepMultipleServos(int indices[], int targets[], int count) {
  // Sweep multiple servos simultaneously
  for (int step = 1; step <= SWEEP_STEPS; ++step) {
    float frac = (float)step / (float)SWEEP_STEPS;
    for (int i = 0; i < count; ++i) {
      int idx = indices[i];
      int start = currentAngles[idx];
      int target = targets[i];
      int ang = start + (int)round((target - start) * frac);
      writeServoImmediate(idx, ang);
    }
    delay(STEP_DELAY_MS);
  }
  for (int i = 0; i < count; ++i) {
    currentAngles[indices[i]] = targets[i];
  }
}

// =====================================================
// HIGH-LEVEL MOVEMENT FUNCTIONS
// =====================================================

void engageArm(int baseServo) {
  Serial.printf("  Engaging arm %d\n", baseServo/2);
  sweepServoTo(baseServo, BASE_FORWARD);
  delay(200);
}

void retractArm(int baseServo) {
  Serial.printf("  Retracting arm %d\n", baseServo/2);
  sweepServoTo(baseServo, BASE_BACK);
  delay(200);
}

void rotateFace(int faceServo, bool clockwise) {
  Serial.printf("  Rotating face %d %s\n", faceServo/2, clockwise ? "CW" : "CCW");
  int targetAngle = clockwise ? FACE_CW : FACE_CCW;
  sweepServoTo(faceServo, targetAngle);
  delay(500);  // Hold the rotation
  sweepServoTo(faceServo, FACE_HOME);
  delay(300);
}

// =====================================================
// CUBE FACE MOVEMENTS
// =====================================================

void moveFront(bool clockwise, int times) {
  // Front = Green face
  Serial.printf("Moving F%s\n", clockwise ? "" : "'");
  for (int i = 0; i < times; i++) {
    Serial.println("  Engaging Front arm");
    engageArm(FRONT_BASE);
    delay(300);  // Wait for arm to fully engage
    Serial.println("  Rotating Front face");
    rotateFace(FRONT_FACE, clockwise);
    Serial.println("  Retracting Front arm");
    retractArm(FRONT_BASE);
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

void moveRight(bool clockwise, int times) {
  // Right = Red face
  Serial.printf("Moving R%s\n", clockwise ? "" : "'");
  for (int i = 0; i < times; i++) {
    Serial.println("  Engaging Right arm");
    engageArm(RIGHT_BASE);
    delay(300);
    Serial.println("  Rotating Right face");
    rotateFace(RIGHT_FACE, clockwise);
    Serial.println("  Retracting Right arm");
    retractArm(RIGHT_BASE);
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

void moveBack(bool clockwise, int times) {
  // Back = Blue face
  Serial.printf("Moving B%s\n", clockwise ? "" : "'");
  for (int i = 0; i < times; i++) {
    Serial.println("  Engaging Back arm");
    engageArm(BACK_BASE);
    delay(300);
    Serial.println("  Rotating Back face");
    rotateFace(BACK_FACE, clockwise);
    Serial.println("  Retracting Back arm");
    retractArm(BACK_BASE);
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

void moveLeft(bool clockwise, int times) {
  // Left = Orange face
  Serial.printf("Moving L%s\n", clockwise ? "" : "'");
  for (int i = 0; i < times; i++) {
    Serial.println("  Engaging Left arm");
    engageArm(LEFT_BASE);
    delay(300);
    Serial.println("  Rotating Left face");
    rotateFace(LEFT_FACE, clockwise);
    Serial.println("  Retracting Left arm");
    retractArm(LEFT_BASE);
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

void moveTop(bool clockwise, int times) {
  // Top = White face (U)
  // Steps: 1) Retract Front & Back, 2) Rotate Left & Right 90°, 3) Engage Front & Back
  Serial.printf("Moving U%s\n", clockwise ? "" : "'");
  
  for (int i = 0; i < times; i++) {
    Serial.println("  Step 1: Retracting Front & Back arms");
    retractArm(FRONT_BASE);
    retractArm(BACK_BASE);
    
    Serial.println("  Step 2: Rotating Left & Right arms 90°");
    engageArm(LEFT_BASE);
    engageArm(RIGHT_BASE);
    rotateFace(LEFT_FACE, clockwise);
    rotateFace(RIGHT_FACE, clockwise);
    retractArm(LEFT_BASE);
    retractArm(RIGHT_BASE);
    
    Serial.println("  Step 3: Engaging Front & Back arms (completes rotation)");
    engageArm(FRONT_BASE);
    engageArm(BACK_BASE);
    delay(300);
    retractArm(FRONT_BASE);
    retractArm(BACK_BASE);
    
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

void moveBottom(bool clockwise, int times) {
  // Bottom = Yellow face (D)
  // Steps: 1) Retract Left & Right, 2) Rotate Front & Back 90°, 3) Engage Left & Right
  Serial.printf("Moving D%s\n", clockwise ? "" : "'");
  
  for (int i = 0; i < times; i++) {
    Serial.println("  Step 1: Retracting Left & Right arms");
    retractArm(LEFT_BASE);
    retractArm(RIGHT_BASE);
    
    Serial.println("  Step 2: Rotating Front & Back arms 90°");
    engageArm(FRONT_BASE);
    engageArm(BACK_BASE);
    rotateFace(FRONT_FACE, clockwise);
    rotateFace(BACK_FACE, clockwise);
    retractArm(FRONT_BASE);
    retractArm(BACK_BASE);
    
    Serial.println("  Step 3: Engaging Left & Right arms (completes rotation)");
    engageArm(LEFT_BASE);
    engageArm(RIGHT_BASE);
    delay(300);
    retractArm(LEFT_BASE);
    retractArm(RIGHT_BASE);
    
    if (i < times - 1) delay(MOVE_DELAY_MS);
  }
}

// =====================================================
// MOVE PARSING
// =====================================================

void applyMove(char face, int modifier) {
  bool clockwise = (modifier >= 0);
  int times = (modifier == 2 || modifier == -2) ? 2 : 1;
  
  switch(face) {
    case 'F': moveFront(clockwise, times); break;
    case 'R': moveRight(clockwise, times); break;
    case 'B': moveBack(clockwise, times); break;
    case 'L': moveLeft(clockwise, times); break;
    case 'U': moveTop(clockwise, times); break;
    case 'D': moveBottom(clockwise, times); break;
    default:
      Serial.printf("Unknown face: %c\n", face);
      return;
  }
  delay(MOVE_DELAY_MS);
}

void parseAndApplyToken(String token) {
  token.trim();
  if (token.length() == 0) return;

  // Handle calibration
  if (token.startsWith("CAL,")) {
    int comma1 = token.indexOf(',');
    int comma2 = token.indexOf(',', comma1+1);
    if (comma1 >= 0 && comma2 > comma1) {
      int ch = token.substring(comma1+1, comma2).toInt();
      int ang = token.substring(comma2+1).toInt();
      if (ch >= 0 && ch < 8 && ang >= 0 && ang <= 180) {
        currentAngles[ch] = ang;
        homeAngles[ch] = ang;
        sweepServoTo(ch, ang);
        Serial.printf("CAL: Servo %d -> %d°\n", ch, ang);
      }
    }
    return;
  }

  if (token.equalsIgnoreCase("HOME")) {
    Serial.println("Returning to HOME position");
    for (int i = 0; i < 8; i++) {
      sweepServoTo(i, homeAngles[i]);
      delay(100);
    }
    Serial.println("HOME complete");
    return;
  }

  if (token.equalsIgnoreCase("PING")) {
    Serial.println("OK");
    return;
  }

  // Test individual servos
  if (token.startsWith("TEST,")) {
    // Format: TEST,<servo_index>
    int comma = token.indexOf(',');
    if (comma >= 0) {
      int servo = token.substring(comma+1).toInt();
      if (servo >= 0 && servo < 8) {
        Serial.printf("Testing servo %d\n", servo);
        if (servo % 2 == 0) {
          // Base servo test
          Serial.println("  Moving to 90° (forward)");
          sweepServoTo(servo, 90);
          delay(1000);
          Serial.println("  Moving to 0° (back)");
          sweepServoTo(servo, 0);
          delay(1000);
        } else {
          // Face servo test
          Serial.println("  Moving to 0° (CW)");
          sweepServoTo(servo, 0);
          delay(1000);
          Serial.println("  Moving to 90° (home)");
          sweepServoTo(servo, 90);
          delay(1000);
          Serial.println("  Moving to 180° (CCW)");
          sweepServoTo(servo, 180);
          delay(1000);
          Serial.println("  Moving to 90° (home)");
          sweepServoTo(servo, 90);
        }
        Serial.println("Test complete");
      }
    }
    return;
  }

  // Parse cube move
  token.replace(",", "");
  token.replace(" ", "");
  token.trim();
  if (token.length() == 0) return;

  char face = token.charAt(0);
  if (face >= 'a' && face <= 'z') face = face - 'a' + 'A';

  int modifier = 1; // 1 = CW, -1 = CCW, 2 = CW twice, -2 = CCW twice
  if (token.length() >= 2) {
    char c1 = token.charAt(1);
    if (c1 == '\'') modifier = -1;
    else if (c1 == '2') modifier = 2;
  }
  
  if (token.endsWith("'")) modifier = -1;
  if (token.endsWith("2")) modifier = 2;

  applyMove(face, modifier);
}

void parseAndApplySequence(String seq) {
  seq.trim();
  if (seq.length() == 0) return;

  seq.replace(',', ' ');

  int start = 0;
  int moveCount = 0;
  
  while (start < seq.length()) {
    int nextSpace = seq.indexOf(' ', start);
    if (nextSpace < 0) nextSpace = seq.length();
    String token = seq.substring(start, nextSpace);
    if (token.length() > 0) {
      parseAndApplyToken(token);
      moveCount++;
    }
    start = nextSpace + 1;
  }
  
  Serial.printf("\nDONE - Completed %d moves\n", moveCount);
}

// =====================================================
// SETUP & LOOP
// =====================================================

void setup() {
  Serial.begin(115200);
  Wire.begin();
  pwm.begin();
  pwm.setPWMFreq(PWM_FREQ);

  delay(1000);

  Serial.println("\n===========================================");
  Serial.println("4-ARM RUBIK'S CUBE ROBOT - ESP32 Controller");
  Serial.println("===========================================");
  
  // Initialize all servos to home positions
  Serial.println("Initializing servos...");
  for (int i = 0; i < 8; i++) {
    currentAngles[i] = homeAngles[i];
    writeServoImmediate(i, currentAngles[i]);
    delay(100);
  }

  Serial.println("\nArm Configuration:");
  Serial.println("  Front  (Green)  = Servo 0 (base), 1 (face)");
  Serial.println("  Right  (Red)    = Servo 2 (base), 3 (face)");
  Serial.println("  Back   (Blue)   = Servo 4 (base), 5 (face)");
  Serial.println("  Left   (Orange) = Servo 6 (base), 7 (face)");
  Serial.println("\nInitial Positions:");
  Serial.println("  Base servos: 0° (retracted)");
  Serial.println("  Face servos: 90° (neutral)");
  Serial.println("\nCommands:");
  Serial.println("  Move sequence: R U R' U' F2");
  Serial.println("  HOME - return all servos to initial positions");
  Serial.println("  PING - test connection");
  Serial.println("  CAL,<servo>,<angle> - calibrate servo");
  Serial.println("  TEST,<servo> - test individual servo (0-7)");
  Serial.println("\nReady for commands!\n");
}

void loop() {
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      String line = inputBuffer;
      inputBuffer = "";
      line.trim();
      if (line.length() > 0) {
        Serial.printf("\n>>> Received: [%s]\n\n", line.c_str());
        parseAndApplySequence(line);
      }
    } else {
      inputBuffer += c;
      if (inputBuffer.length() > 300) {
        inputBuffer = inputBuffer.substring(inputBuffer.length()-300);
      }
    }
  }
}