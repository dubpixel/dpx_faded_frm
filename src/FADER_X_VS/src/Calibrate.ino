// ================================================================================
// SKETCH - Fader wiper calibration
// ================================================================================
// Finds each fader's real end-stop readings and stores them per fader.
// ================================================================================
// PROJECT: dpx_faded_frm
// ================================================================================
//
// File: Calibrate.ino
// Purpose: Non-blocking calibration state machine. For one fader (or all enabled
//          faders, one at a time to limit motor current) it drives gently into one
//          end stop, waits for the wiper reading to stop changing, then does the
//          same toward the other end, and stores the min/max raw ADC values.
// Dependencies: fader1..fader8 (FADER_X.ino), Fader::testDrive() (motor test
//               override: deadman + disabled-fader lockout), Fader::saveCalibration()
//
// Triggered from the serial CLI ("calibrate") and the /motor page; calibrateLoop()
// is called every pass of loop().
//
// ================================================================================

#define CAL_SPEED 120            // gentle PWM; full travel takes well under a second
#define CAL_LEG_TIMEOUT_MS 2500  // must stay below Fader's 3 s continuous-drive cap
#define CAL_STALL_MS 250         // wiper unchanged this long while driving = end stop
#define CAL_MOVE_EPS 8           // raw counts of change that count as "still moving"
#define CAL_PAUSE_MS 250         // coast between legs and between faders

static Fader* const calFaders[8] = {&fader1, &fader2, &fader3, &fader4, &fader5, &fader6, &fader7, &fader8};

static int calFader = -1;                 // fader being calibrated (0-7), -1 = idle
static boolean calAll = false;            // true while working through every enabled fader
static byte calPhase = 0;                 // 0 = leg toward pin A, 1 = leg toward pin B
static boolean calLegRunning = false;
static unsigned long calLegStart = 0;
static unsigned long calLastMove = 0;     // last time the wiper reading changed
static unsigned long calPauseUntil = 0;
static int calRef = 0;                    // reading the stall detector compares against
static int calEnd[2] = {0, 0};            // raw reading found at each end
static char calMsg[72] = "idle";

// Active fader (0-7) or -1.
int calibrationActive(){
  return calFader;
}

// Last progress/result message (no quotes, safe to embed in JSON).
const char* calibrationMessage(){
  return calMsg;
}

static int calNextEnabled(int from){
  for(int i = from; i < 8; i++){
    if(calFaders[i]->getMode() != -1){ return i; }
  }
  return -1;
}

static void calBegin(int f){
  calFader = f;
  calPhase = 0;
  calLegRunning = false;
  calPauseUntil = 0;
  snprintf(calMsg, sizeof(calMsg), "fader %i: finding end stops", f + 1);
  Serial.printf("calibrating fader %i...\n", f + 1);
}

static void calNextOrDone(){
  int n = calAll ? calNextEnabled(calFader + 1) : -1;
  if(n >= 0){
    calBegin(n);
    calPauseUntil = millis() + CAL_PAUSE_MS;
  }else{
    calFader = -1;
    calAll = false;
  }
}

// f = 0-7 for one fader, 8 for every enabled fader. Returns false if busy,
// the fader is disabled, or nothing to do (reason in calibrationMessage()).
boolean calibrateStart(int f){
  if(calFader >= 0){
    snprintf(calMsg, sizeof(calMsg), "busy: calibrating fader %i", calFader + 1);
    return false;
  }
  if(f == 8){
    int n = calNextEnabled(0);
    if(n < 0){
      snprintf(calMsg, sizeof(calMsg), "no enabled faders to calibrate");
      return false;
    }
    calAll = true;
    calBegin(n);
    return true;
  }
  if(f < 0 || f > 7){
    snprintf(calMsg, sizeof(calMsg), "bad fader number");
    return false;
  }
  if(calFaders[f]->getMode() == -1){
    snprintf(calMsg, sizeof(calMsg), "fader %i is disabled (no wiper detected)", f + 1);
    return false;
  }
  calAll = false;
  calBegin(f);
  return true;
}

void calibrateAbort(){
  if(calFader >= 0){
    calFaders[calFader]->testDrive(0, 0, 0);
    snprintf(calMsg, sizeof(calMsg), "calibration aborted");
    Serial.println(calMsg);
    calFader = -1;
    calAll = false;
    calLegRunning = false;
  }
}

// Called every pass of loop(); does nothing unless a calibration is active.
void calibrateLoop(){
  if(calFader < 0){ return; }

  unsigned long now = millis();
  if(now < calPauseUntil){ return; }   // coasting between legs

  Fader *f = calFaders[calFader];
  byte dir = (calPhase == 0) ? 1 : 2;

  if(!calLegRunning){
    if(!f->testDrive(dir, CAL_SPEED, 300)){
      snprintf(calMsg, sizeof(calMsg), "fader %i: could not drive (disabled?)", calFader + 1);
      Serial.println(calMsg);
      calNextOrDone();
      return;
    }
    calLegRunning = true;
    calLegStart = now;
    calRef = f->getRawPosition();
    calLastMove = now;
    return;
  }

  f->testDrive(dir, CAL_SPEED, 300);   // re-arm the deadman every pass

  int raw = f->getRawPosition();
  if(abs(raw - calRef) > CAL_MOVE_EPS){
    calRef = raw;
    calLastMove = now;
  }

  if(now - calLastMove >= CAL_STALL_MS){
    // The wiper stopped moving while we were driving: that is the end stop.
    calEnd[calPhase] = raw;
    f->testDrive(0, 0, 0);
    calLegRunning = false;
    calPauseUntil = now + CAL_PAUSE_MS;

    if(calPhase == 0){
      calPhase = 1;
      return;
    }

    int mn = min(calEnd[0], calEnd[1]);
    int mx = max(calEnd[0], calEnd[1]);
    if(f->saveCalibration(mn, mx)){
      snprintf(calMsg, sizeof(calMsg), "fader %i: min %i max %i saved", calFader + 1, mn, mx);
    }else{
      snprintf(calMsg, sizeof(calMsg), "fader %i: span %i too small (min %i max %i), not saved",
        calFader + 1, mx - mn, mn, mx);
    }
    Serial.println(calMsg);
    calNextOrDone();
    return;
  }

  if(now - calLegStart > CAL_LEG_TIMEOUT_MS){
    f->testDrive(0, 0, 0);
    calLegRunning = false;
    snprintf(calMsg, sizeof(calMsg), "fader %i: no end stop found (leg %c), not saved",
      calFader + 1, calPhase == 0 ? 'A' : 'B');
    Serial.println(calMsg);
    calNextOrDone();
  }
}
