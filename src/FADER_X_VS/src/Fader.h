#include <Arduino.h>
#pragma once

extern int globalFaderTargets[255];

class Fader {
  
  private:
    int rawPosition = 0;
    int motorPinA;
    int motorPinB;
    int readPin;
    int mode = 0;
    long lastTouchEvent = 0;
    long lastMotorEvent = 0;
    long lastModeStart = 0;
    int lastTouchValue = 0;
    int lastStartPosition = 0;
    int easeSpeed = 0;
    int lastTarget = 0;

    // Motor test page state (see testDrive()). While testActive, loop() bypasses
    // the normal Rest/Touch/Motor state machine and drives the H-bridge directly.
    bool testActive = false;
    int testDir = 0;          // 1 = PWM on pin A, 2 = PWM on pin B
    int testSpeed = 0;        // 0-255 PWM
    long testUntil = 0;       // millis() deadline; the web page must keep refreshing it (deadman)
    long testRunStart = 0;    // start of the current continuous run, for the max-run cap
 
  public:
    Fader(int r, int realIndex);    

    void setup(byte index);
    void loop();

    void touchLoop();
    void motorLoop();
    void ledUpdate();
    void pause();
    void unpause();
    void tick();
    void setTarget(int position);
    void setMode(int m);
    void updateChannel();
    void setTargetToCurrentPosition();
    int getPositionTrimmed();
    int getPosition();
    int getMode();
    byte getChannel();
    int getTarget();

    // Motor test page helpers. dir: 0 = stop, 1 = drive pin A, 2 = drive pin B.
    // Returns false if the fader is disabled (no wiper detected) and was not driven.
    bool testDrive(int dir, int speed, unsigned int ms);
    boolean isTesting();
    int getMotorPinA();
    int getMotorPinB();
    int getRawPosition();
    
    void label(String text);
    
    byte index = 0;
    byte realIndex = 0;
    byte channel = 0;
    
};

class Encoder {

  private:
    
    
  public:
    void label(String text);

    int value = 0;
    int channel = 0;
    int realIndex = 0;
    int direction = 0;
  
};
