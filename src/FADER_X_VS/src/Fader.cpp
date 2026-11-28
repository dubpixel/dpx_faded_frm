#include "Fader.h"
#include <Arduino.h>
#include <Easing.h>
#include <EEPROM.h>

extern byte globalPage;
extern byte ledPageHues[4];
extern int globalFaderTargets[255];
extern byte globalFaderChannels[32];
extern void touchEvent(Fader* fader);
extern void motorEvent(Fader* fader);

extern byte globalTouchSensitivity;
extern unsigned short globalMessageWaitMillis;
extern int globalMotorMinSpeed;
extern int globalMotorSpeedScale;
extern unsigned short globalMotorFrequency;
extern boolean globalRotated;
extern byte globalMotherboardRevision;
extern long globalLastBoot;

static byte PINS_1_A[8] = {0, 2, 4, 6, 8, 10, 24, 28};
static byte PINS_1_B[8] = {1, 3, 5, 7, 9, 12, 25, 29};
static byte PINS_2_A[8] = {1, 2, 5, 6, 9, 10, 36, 28};
static byte PINS_2_B[8] = {0, 3, 4, 7, 8, 12, 37, 29};

long mils;
boolean firstSetup = true;

#define FMODE_Disabled -1
#define FMODE_Rest 0
#define FMODE_Touch 1
#define FMODE_Motor 2
#define FMODE_Pause 3

// Motor test: longest continuous drive before output is cut until the page releases.
// Protects the motor if a button sticks while the fader sits at the end of its travel.
#define TEST_MAX_RUN_MS 3000
#define TEST_MIN_CMD_MS 50
#define TEST_MAX_CMD_MS 500
#define EaseSpeed 400.0

// After the motor last drove, ignore "touch" for this long: the fader is still coasting and
// settling, and that motion used to be mistaken for a finger, which cancelled the move.
#define TOUCH_LOCKOUT_MS 250
// Calibration storage: 4 bytes per fader (uint16 min, uint16 max), indexed by the
// fader's physical slot (realIndex) so it follows the wiper, not the page order.
#define CAL_EEPROM_BASE 155
#define CAL_DEFAULT_MIN 300
#define CAL_DEFAULT_MAX 3900
#define CAL_MIN_SPAN 1500    // a plausible full-travel wiper span in raw ADC counts

Fader::Fader(int r, int realIndex){
  this->readPin = r;
  this->realIndex = realIndex;
}

EasingFunc<Ease::ExpoOut> ease;



void Fader::setup(byte index){
  if(globalMotherboardRevision==1){
    this->motorPinA = PINS_1_A[this->realIndex];
    this->motorPinB = PINS_1_B[this->realIndex];
  }else if(globalMotherboardRevision==2 || globalMotherboardRevision==3 || globalMotherboardRevision==4){   // 4 = dpx faders v0.5, same motor pins as V1.4+
    this->motorPinA = PINS_2_A[this->realIndex];
    this->motorPinB = PINS_2_B[this->realIndex];
  }
  
  // dpx faders v0.5 has four faders. Faders 5 to 8 stay disabled and their pins are never
  // configured: the wiper pins 16-19 are free for other uses (18/19 are the I2C header on later
  // boards) and the motor pins 8-12, 28, 29, 36, 37 belong to nothing here.
  if(globalMotherboardRevision==4 && this->realIndex >= 4){
    this->index = index;
    setMode(FMODE_Disabled);
    return;
  }

  pinMode(this->motorPinA, OUTPUT);
  pinMode(this->motorPinB, OUTPUT);
  pinMode(this->readPin, INPUT_PULLUP);
  
  //Serial.println(analogRead(this->readPin));
  
  if(analogRead(this->readPin)>4075){
    setMode(FMODE_Disabled);
  }

  analogWriteFrequency(motorPinA, globalMotorFrequency);
  analogWriteFrequency(motorPinB, globalMotorFrequency);

  this->index = index;
  this->loadCalibration();
  this->updateChannel();

  ease.duration(EaseSpeed);
}



void Fader::loop(){
  if(this->mode == FMODE_Disabled){ return; }
  mils = millis();

  // Motor test override: drive the pins directly, keep reading the wiper so the
  // page can show movement, and hand control back once commands stop arriving.
  if(this->testActive){
    this->rawPosition = analogRead(this->readPin);

    if(mils < this->testUntil && mils-this->testRunStart < TEST_MAX_RUN_MS){
      analogWrite(this->motorPinA, this->testDir==1 ? this->testSpeed : 0);
      analogWrite(this->motorPinB, this->testDir==2 ? this->testSpeed : 0);
      this->lastMotorEvent = mils;   // keeps the touch lockout going while the test drives
    }else{
      analogWrite(this->motorPinA, 0);
      analogWrite(this->motorPinB, 0);

      if(mils >= this->testUntil){
        // Commands lapsed: resume normal behavior without chasing the old target.
        this->testActive = false;
        this->setTargetToCurrentPosition();
        this->lastTarget = globalFaderTargets[this->channel];
#ifdef FADER_DEBUG
        Serial.printf("[dbg %lu] fader%d test handback: target now %d (pos %d)\n", millis(), this->realIndex + 1,
          globalFaderTargets[this->channel], this->getPosition());
#endif
        setMode(FMODE_Rest);
      }
    }
    return;
  }

  int target = globalFaderTargets[this->channel];
  
  if(mils-globalLastBoot < 100){
    this->rawPosition = analogRead(this->readPin);
    target = this->getPosition();
    return;
  }


  int distanceToTarget = abs(this->getPosition()-target);
  if(target==0 && this->getPosition()<0){
    distanceToTarget = 0;
  }
  if(target==1023 && this->getPosition()>1023){
    distanceToTarget = 0;
  }



  // True while the motor has just been driving (see TOUCH_LOCKOUT_MS).
  boolean touchLockout = (mils-this->lastMotorEvent) <= TOUCH_LOCKOUT_MS;

  switch(this->mode){
    
    case FMODE_Rest:
      
      // While the motor has just been driving, track the wiper instead of treating its motion as a touch.
      if(touchLockout){
        this->rawPosition = analogRead(this->readPin);
      }

      if(!touchLockout && abs(this->rawPosition-analogRead(this->readPin))>globalTouchSensitivity){
        setMode(FMODE_Touch); 
        
      }else if((distanceToTarget>6 && this->lastTarget!=target) || distanceToTarget>20){
        setMode(FMODE_Motor);
        this->lastMotorEvent = mils;
        this->lastStartPosition = this->getPosition();
        
      }
      analogWrite(this->motorPinA, 0);
      analogWrite(this->motorPinB, 0);
      break;

      
    case FMODE_Touch:
      this->rawPosition = analogRead(this->readPin);
      this->touchLoop();
      break;


    case FMODE_Motor:
      if(this->lastTarget!=target){
        setMode(FMODE_Motor);
        this->lastMotorEvent = mils;
        this->lastStartPosition = this->getPosition();
      }
      this->rawPosition = analogRead(this->readPin);
      this->motorLoop();
      break;


    case FMODE_Pause:
      analogWrite(this->motorPinA, 0);
      analogWrite(this->motorPinB, 0);
      break;
    
  }

  this->lastTarget = target;

}


void Fader::touchLoop(){
  int pos = this->getPosition();

  // constant flutter between 2 values if distance check is less than 3
  if(abs(globalFaderTargets[this->channel]-pos)>3 && mils-this->lastTouchEvent>globalMessageWaitMillis){
    globalFaderTargets[this->channel] = pos;
#ifdef FADER_DEBUG
    Serial.printf("[dbg %lu] fader%d touchLoop sets target=%d\n", millis(), this->realIndex + 1, pos);
#endif
    this->lastTouchEvent = mils;
    touchEvent(this);
  }
  
  if(mils-this->lastTouchEvent > 300){ 
    setMode(FMODE_Rest);
    
  }
  
}

void Fader::motorLoop(){

  int target = globalFaderTargets[this->channel];
  this->easeSpeed = 100+abs(target-this->lastStartPosition)/2;
  ease.duration(this->easeSpeed);

  if(mils-this->lastModeStart > max(this->easeSpeed+200, globalMessageWaitMillis)){
    motorEvent(this);
    setMode(FMODE_Rest);

  }else{
    int distance = target-this->getPosition();
    
    if(mils-this->lastModeStart < EaseSpeed && mils-this->lastModeStart>0){
      int scaledTarget = this->lastStartPosition+((target-this->lastStartPosition)*(ease.get(mils-this->lastModeStart)));
      distance = scaledTarget-this->getPosition();
    }
  
    if(globalRotated){
      distance = distance*-1;
    }

    int speed = min(globalMotorMinSpeed+abs(distance)/globalMotorSpeedScale, 255);

    if(distance>8){
      analogWrite(this->motorPinA, speed);
      analogWrite(this->motorPinB, 0);
      this->lastMotorEvent = mils;
    }else if(distance<-8){
      analogWrite(this->motorPinA, 0);
      analogWrite(this->motorPinB, speed);
      this->lastMotorEvent = mils;
    }else{
      analogWrite(this->motorPinA, 0);
      analogWrite(this->motorPinB, 0);
    }

    

  }

  
}


int Fader::getPositionTrimmed(){
  return min(max(this->getPosition(), 0), 1023);
}
int Fader::getPosition(){
  if(globalRotated){
    return map(this->rawPosition, this->calMin, this->calMax, 1023, 0);
  }else{
    return map(this->rawPosition, this->calMin, this->calMax, 0, 1023);
  }
  
}
void Fader::pause(){
  if(this->mode!=FMODE_Disabled){
    setMode(FMODE_Pause);
  }
}
void Fader::unpause(){
  if(this->mode!=FMODE_Disabled){
    setMode(FMODE_Rest);
  }
}
void Fader::updateChannel(){
  this->channel = globalFaderChannels[this->index+8*globalPage];
  
  if(globalMotherboardRevision==3){   // Serial8 display: upstream V1.8+ only (the dpx boards have none)
    Serial8.print('L');
    Serial8.print(this->index);
    Serial8.print("/0@");
    Serial8.println(this->channel);
  }
}
byte Fader::getChannel(){
  return this->channel;
}
int Fader::getMode(){
  return this->mode;
}
int Fader::getTarget(){
  return globalFaderTargets[this->channel];
}
void Fader::setMode(int m){
#ifdef FADER_DEBUG
  // Build with -D FADER_DEBUG=1 to log every mode change with the target/position it saw.
  Serial.printf("[dbg %lu] fader%d mode %d->%d target=%d pos=%d raw=%d\n", millis(), this->realIndex + 1,
    this->mode, m, globalFaderTargets[this->channel], this->getPosition(), this->rawPosition);
#endif
//   Serial.print("---------- mode ");

//   switch(m) {
//     case FMODE_Disabled:
//       Serial.println("Disabled");
//       break;
//     case FMODE_Rest:
//       Serial.println("Rest");
//       break;
//     case FMODE_Touch:
//         Serial.println("Touch");
//       break;
//     case FMODE_Motor:
//         Serial.println("Motor");
//       break;
//     case FMODE_Pause:
//         Serial.println("Pause");
//       break;
//   }
  this->lastModeStart = millis();
  this->mode = m;

  if(globalMotherboardRevision==3){   // Serial8 display: upstream V1.8+ only (the dpx boards have none)
    Serial8.print('T');
    Serial8.print(String(this->index));
    if(m==FMODE_Touch){
      Serial8.println("@1");
    }else{
      Serial8.println("@0");
    }
  }
}

void Fader::label(String text){
  Serial.println();
  if(globalMotherboardRevision==3){   // Serial8 display: upstream V1.8+ only (the dpx boards have none)
    Serial8.write('L');
    Serial8.print(this->index);
    Serial8.print("/2@");
    Serial8.println(text);
  }
}

void Encoder::label(String text){
  if(globalMotherboardRevision==3){   // Serial8 display: upstream V1.8+ only (the dpx boards have none)
    Serial8.write('L');
    Serial8.print(0);
    Serial8.print("/1@");
    Serial8.println(text);
  }
}
void Fader::setTargetToCurrentPosition(){
  this->rawPosition = analogRead(this->readPin);
  globalFaderTargets[this->channel] = this->getPosition();
}


// ---- Motor test page support -------------------------------------------------

bool Fader::testDrive(int dir, int speed, unsigned int ms){
  // A disabled fader has no wiper reading, and on some board revisions its motor
  // pins are shared with other functions, so never drive it.
  if(this->mode == FMODE_Disabled){ return false; }

  long now = millis();

  if(dir!=1 && dir!=2){
    // Stop request: cut output immediately; loop() hands control back next pass.
    analogWrite(this->motorPinA, 0);
    analogWrite(this->motorPinB, 0);
    this->testUntil = now;
    return true;
  }

  // A gap of more than 300 ms since the last command starts a new run (resets the cap).
  if(!this->testActive || now > this->testUntil+300){
    this->testRunStart = now;
  }

  this->testDir = dir;
  this->testSpeed = constrain(speed, 0, 255);
  this->testUntil = now + constrain((int)ms, TEST_MIN_CMD_MS, TEST_MAX_CMD_MS);
  this->testActive = true;
  return true;
}

boolean Fader::isTesting(){
  return this->testActive;
}
int Fader::getMotorPinA(){
  return this->motorPinA;
}
int Fader::getMotorPinB(){
  return this->motorPinB;
}
int Fader::getRawPosition(){
  return this->rawPosition;
}


// ---- Calibration ---------------------------------------------------------------

// Reads this fader's stored range; anything implausible (unwritten EEPROM reads
// 0xFFFF, or a corrupt span) falls back to the stock 300..3900.
void Fader::loadCalibration(){
  uint16_t mn = 0, mx = 0;
  EEPROM.get(CAL_EEPROM_BASE + 4 * this->realIndex, mn);
  EEPROM.get(CAL_EEPROM_BASE + 4 * this->realIndex + 2, mx);

  if(mx <= 4095 && mx > mn && (mx - mn) >= CAL_MIN_SPAN){
    this->calMin = mn;
    this->calMax = mx;
  }else{
    this->calMin = CAL_DEFAULT_MIN;
    this->calMax = CAL_DEFAULT_MAX;
  }
}

// Returns false (and stores nothing) if the range is not plausible.
boolean Fader::saveCalibration(int rawMin, int rawMax){
  if(rawMin < 0 || rawMax > 4095 || rawMax <= rawMin || (rawMax - rawMin) < CAL_MIN_SPAN){
    return false;
  }
  EEPROM.put(CAL_EEPROM_BASE + 4 * this->realIndex, (uint16_t)rawMin);
  EEPROM.put(CAL_EEPROM_BASE + 4 * this->realIndex + 2, (uint16_t)rawMax);
  this->calMin = rawMin;
  this->calMax = rawMax;
  return true;
}

void Fader::resetCalibration(){
  EEPROM.put(CAL_EEPROM_BASE + 4 * this->realIndex, (uint16_t)CAL_DEFAULT_MIN);
  EEPROM.put(CAL_EEPROM_BASE + 4 * this->realIndex + 2, (uint16_t)CAL_DEFAULT_MAX);
  this->calMin = CAL_DEFAULT_MIN;
  this->calMax = CAL_DEFAULT_MAX;
}

int Fader::getCalMin(){
  return this->calMin;
}
int Fader::getCalMax(){
  return this->calMax;
}
