/*
  NeuroTone: Arduino controller (two knobs, one button, built-in gyroscope)
  Board: Arduino Nano 33 IoT

  Potentiometer 1 center/wiper: A0
  Potentiometer 2 center/wiper: A1
  Play/Pause button: A6 -> button -> GND
  Gyroscope: the LSM6DS3 on the board. No wiring. Install the library
  "Arduino_LSM6DS3" from Arduino IDE > Library Manager before uploading.

  CSV over USB Serial, 20 lines per second:
    pot1,pot2,button1,gx,gy,gz
  Button value is 1 while pressed, 0 while released.
  gx, gy, gz are rotation speed in degrees per second (whole numbers).
  If the gyroscope cannot start, the line is the older three fields: pot1,pot2,button1
  Both potentiometers are powered from 3.3V and GND.
*/

#include <Arduino_LSM6DS3.h>

const int POT1 = A0;
const int POT2 = A1;
const int BUTTON_PLAY = A6;

bool haveGyro = false;
int gx = 0, gy = 0, gz = 0;

void setup() {
  Serial.begin(115200);
  analogReadResolution(10); // potentiometer readings: 0-1023
  pinMode(BUTTON_PLAY, INPUT_PULLUP);
  haveGyro = IMU.begin();
  Serial.println("Controller test started");
  Serial.println(haveGyro ? "Pot1,Pot2,Button1,GyroX,GyroY,GyroZ" : "Pot1,Pot2,Button1 (gyroscope not found)");
}

void loop() {
  int pot1 = analogRead(POT1);
  int pot2 = analogRead(POT2);
  int button1 = digitalRead(BUTTON_PLAY) == LOW ? 1 : 0;

  if (haveGyro && IMU.gyroscopeAvailable()) {
    float x, y, z;
    IMU.readGyroscope(x, y, z);   // degrees per second
    gx = (int)round(x);
    gy = (int)round(y);
    gz = (int)round(z);
  }

  Serial.print(pot1);
  Serial.print(',');
  Serial.print(pot2);
  Serial.print(',');
  Serial.print(button1);
  if (haveGyro) {
    Serial.print(',');
    Serial.print(gx);
    Serial.print(',');
    Serial.print(gy);
    Serial.print(',');
    Serial.print(gz);
  }
  Serial.println();

  delay(50); // 20 readings per second
}
