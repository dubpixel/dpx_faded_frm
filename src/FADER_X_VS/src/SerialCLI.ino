// ================================================================================
// SKETCH - Serial command line (status dump, motor drive)
// ================================================================================
// Type commands into the serial monitor (115200). Type "help" for the list.
// ================================================================================
// PROJECT: dpx_faded_frm
// ================================================================================
//
// File: SerialCLI.ino
// Purpose: Non-blocking line-based serial commands: "status" dumps firmware,
//          network and per-fader state; "heartbeat" toggles a periodic status
//          line; "drive"/"stop" run a motor through Fader::testDrive().
// Dependencies: fader1..fader8, net, globals defined in FADER_X.ino; Fader.cpp
//
// ================================================================================

#define CLI_BUF_LEN 64

static char cliBuf[CLI_BUF_LEN];
static byte cliLen = 0;
static unsigned long cliLastCharMs = 0;   // when the last character arrived
#define CLI_IDLE_RUN_MS 400                // run a pending line after this much silence
static boolean cliHeartbeatOn = false;

// "drive" runs one motor for a bounded time. The command is re-armed every loop so
// Fader::testDrive()'s 300 ms deadman still applies if the loop ever stalls.
#define CLI_MAX_DRIVE_MS 3000
#define CLI_DEFAULT_DRIVE_MS 500
static int cliDriveFader = -1;            // 0-7, or -1 when idle
static int cliDriveDir = 0;               // 1 = pin A, 2 = pin B
static int cliDriveSpeed = 0;             // PWM 0-255
static unsigned long cliDriveUntil = 0;   // millis() when the drive ends

static Fader* const cliFaders[8] = {&fader1, &fader2, &fader3, &fader4, &fader5, &fader6, &fader7, &fader8};

static const char* cliModeName(int m){
  switch(m){
    case -1: return "disabled";
    case 0:  return "rest";
    case 1:  return "touch";
    case 2:  return "motor";
    case 3:  return "pause";
  }
  return "?";
}

// One compact line, used by the heartbeat.
static void cliStatusLine(){
  Serial.printf("[%lus] v%i.%i.%i mode %i rev %i link %s ip ",
    millis()/1000, MAJOR, SUBVERSION, PATCH, globalMode, globalMotherboardRevision,
    Ethernet.linkState() ? "up" : "down");
  Serial.print(Ethernet.localIP());
  Serial.print(" pos");
  for(byte i = 0; i < 8; i++){
    Serial.printf(" %i", cliFaders[i]->getMode() == -1 ? -1 : cliFaders[i]->getPositionTrimmed());
  }
  Serial.println();
}

// Full multi-line dump.
static void cliStatus(){
  Serial.println("---- FADER_X status ----");
  Serial.printf("firmware   : %i.%i.%i\n", MAJOR, SUBVERSION, PATCH);
  Serial.printf("uptime     : %lu s\n", millis()/1000);
  Serial.printf("op mode    : %i   page: %i   board rev: %i   rotated: %s\n",
    globalMode, globalPage + 1, globalMotherboardRevision, globalRotated ? "yes" : "no");

  Serial.printf("link       : %s   ip mode: %s\n",
    Ethernet.linkState() ? "up" : "down", net.netMode == 2 ? "DHCP" : "static");
  Serial.print("ip         : "); Serial.println(Ethernet.localIP());
  Serial.print("subnet     : "); Serial.println(Ethernet.subnetMask());
  Serial.print("gateway    : "); Serial.println(Ethernet.gatewayIP());
  Serial.print("destination: "); Serial.print(net.IP_Destination);
  Serial.printf(":%u   listen port: %u\n", net.IP_DestinationPort, net.IP_SelfPort);
  Serial.printf("mac        : %02X:%02X:%02X:%02X:%02X:%02X\n",
    net.getMAC(0), net.getMAC(1), net.getMAC(2), net.getMAC(3), net.getMAC(4), net.getMAC(5));

  if(globalMode == OP_sACN){
    Serial.printf("sACN       : rx %s  tx %s  universe %i  priority %i\n",
      sacnRxEnable ? "on" : "off", sacnTxEnable ? "on" : "off", sacnUniverse, sacnPriority);
  }

  Serial.println("fader  ch   pos   raw  state     pins   cal min..max");
  for(byte i = 0; i < 8; i++){
    Fader *f = cliFaders[i];
    Serial.printf("  %i   %3i  %4i  %4i  %-8s  %2i/%-2i  %4i..%-4i%s\n",
      i + 1, f->getChannel(), f->getPositionTrimmed(), f->getRawPosition(),
      cliModeName(f->getMode()), f->getMotorPinA(), f->getMotorPinB(),
      f->getCalMin(), f->getCalMax(),
      f->isTesting() ? "  [test]" : "");
  }
  Serial.println("------------------------");
}

static void cliHelp(){
  Serial.println("FADER_X serial commands (type one and press Enter):");
  Serial.println("  status              dump firmware, network and fader state");
  Serial.println("  heartbeat on|off    one status line every 10 s (off at boot)");
  Serial.println("  drive <1-8> <A|B> <speed 0-255> [ms]");
  Serial.println("                      run a motor on pin A or B (default 500 ms, max 3000 ms)");
  Serial.println("  stop                stop any motor drive or calibration");
  Serial.println("  calibrate <1-8|all> find each fader's end stops and store its range");
  Serial.println("  calibrate show      print stored ranges");
  Serial.println("  calibrate reset <1-8|all>   restore the stock 300..3900 range");
  Serial.println("  help                this list");
  Serial.println("shortcuts: s status, x stop, h help, c calibrate, d drive, b heartbeat");
}

// Called from serialHeartbeat() every 10 s.
void serialCLIHeartbeat(){
  if(cliHeartbeatOn){ cliStatusLine(); }
}

// Stops the active drive (if any) and hands the fader back to normal operation.
static void cliStopDrive(){
  if(cliDriveFader >= 0){
    cliFaders[cliDriveFader]->testDrive(0, 0, 0);
    cliDriveFader = -1;
  }
}

static void cliDrive(){
  char *fArg = strtok(NULL, " \t");
  char *dArg = strtok(NULL, " \t");
  char *sArg = strtok(NULL, " \t");
  char *mArg = strtok(NULL, " \t");

  int f = fArg ? atoi(fArg) : 0;
  char d = dArg ? toupper(dArg[0]) : 0;
  if(f < 1 || f > 8 || (d != 'A' && d != 'B') || !sArg){
    Serial.println("usage: drive <1-8> <A|B> <speed 0-255> [ms]");
    return;
  }

  int speed = constrain(atoi(sArg), 0, 255);
  int ms = mArg ? constrain(atoi(mArg), 50, CLI_MAX_DRIVE_MS) : CLI_DEFAULT_DRIVE_MS;

  if(calibrationActive() >= 0){
    Serial.println("busy: calibration running (use 'stop')");
    return;
  }
  cliStopDrive();
  if(!cliFaders[f - 1]->testDrive(d == 'A' ? 1 : 2, speed, 300)){
    Serial.printf("fader %i is disabled (no wiper detected), not driving\n", f);
    return;
  }

  cliDriveFader = f - 1;
  cliDriveDir = (d == 'A') ? 1 : 2;
  cliDriveSpeed = speed;
  cliDriveUntil = millis() + ms;
  Serial.printf("driving fader %i pin %c (pin %i) at PWM %i for %i ms\n", f, d,
    d == 'A' ? cliFaders[f - 1]->getMotorPinA() : cliFaders[f - 1]->getMotorPinB(), speed, ms);
}

// Parses "all" -> 8, "1".."8" -> 0..7; returns -1 if invalid.
static int cliFaderArg(const char *a){
  if(!a){ return -1; }
  if(!strcasecmp(a, "all")){ return 8; }
  int n = atoi(a);
  return (n >= 1 && n <= 8) ? n - 1 : -1;
}

static void cliCalibrate(){
  char *a = strtok(NULL, " \t");

  if(a && !strcasecmp(a, "show")){
    for(byte i = 0; i < 8; i++){
      Serial.printf("fader %i: min %4i max %4i%s\n", i + 1, cliFaders[i]->getCalMin(), cliFaders[i]->getCalMax(),
        cliFaders[i]->getMode() == -1 ? "  (disabled)" : "");
    }
    return;
  }

  if(a && !strcasecmp(a, "reset")){
    if(calibrationActive() >= 0){ Serial.println("busy: calibration running (use 'stop')"); return; }
    int t = cliFaderArg(strtok(NULL, " \t"));
    if(t < 0){ Serial.println("usage: calibrate reset <1-8|all>"); return; }
    for(byte i = 0; i < 8; i++){
      if(t == 8 || t == i){ cliFaders[i]->resetCalibration(); }
    }
    Serial.println("calibration reset to 300..3900");
    return;
  }

  int t = cliFaderArg(a);
  if(t < 0){
    Serial.println("usage: calibrate <1-8|all> | calibrate show | calibrate reset <1-8|all>");
    return;
  }
  cliStopDrive();
  if(calibrateStart(t)){
    Serial.println("calibration started: the motor(s) will run into both end stops. 'stop' aborts.");
  }else{
    Serial.println(calibrationMessage());
  }
}

static void cliRun(char *line){
  char *cmd = strtok(line, " \t");
  if(!cmd){ return; }
  for(char *p = cmd; *p; p++){ *p = tolower(*p); }

  // One-letter shortcuts; arguments work the same (c all, d 1 A 100).
  if(cmd[1] == 0){
    switch(cmd[0]){
      case 's': cmd = (char*)"status"; break;
      case 'x': cmd = (char*)"stop"; break;
      case 'h': cmd = (char*)"help"; break;
      case 'c': cmd = (char*)"calibrate"; break;
      case 'd': cmd = (char*)"drive"; break;
      case 'b': cmd = (char*)"heartbeat"; break;
      default: break;     // '?' is already handled below
    }
  }

  if(!strcmp(cmd, "status")){
    cliStatus();

  }else if(!strcmp(cmd, "heartbeat")){
    char *arg = strtok(NULL, " \t");
    if(arg && !strcasecmp(arg, "on")){ cliHeartbeatOn = true; }
    else if(arg && !strcasecmp(arg, "off")){ cliHeartbeatOn = false; }
    else{ Serial.println("usage: heartbeat on|off"); return; }
    Serial.printf("heartbeat %s\n", cliHeartbeatOn ? "on" : "off");

  }else if(!strcmp(cmd, "drive")){
    cliDrive();

  }else if(!strcmp(cmd, "calibrate") || !strcmp(cmd, "cal")){
    cliCalibrate();

  }else if(!strcmp(cmd, "stop")){
    cliStopDrive();
    calibrateAbort();
    Serial.println("stopped");

  }else if(!strcmp(cmd, "help") || !strcmp(cmd, "?")){
    cliHelp();

  }else{
    Serial.printf("unknown command '%s'\n", cmd);
    cliHelp();
  }
}

// Echoes the line so you can see it was received (many serial monitors don't echo),
// then runs it. strtok() in cliRun() destroys the buffer, so echo first.
static void cliSubmit(){
  cliBuf[cliLen] = 0;
  cliLen = 0;
  Serial.println();           // the line itself was echoed as it was typed
  cliRun(cliBuf);
}

// Non-blocking: collects characters until newline, then runs the line.
void serialCLILoop(){
  // Keep an active drive alive until its time is up, then release the fader.
  if(cliDriveFader >= 0){
    if(millis() < cliDriveUntil){
      cliFaders[cliDriveFader]->testDrive(cliDriveDir, cliDriveSpeed, 300);
    }else{
      Fader *f = cliFaders[cliDriveFader];
      cliStopDrive();
      Serial.printf("drive done, position %i (raw %i)\n", f->getPositionTrimmed(), f->getRawPosition());
    }
  }

  while(Serial.available() > 0){
    char c = Serial.read();

    cliLastCharMs = millis();

    if(c == '\n' || c == '\r'){
      if(cliLen > 0){ cliSubmit(); }
    }else if(c == 0x08 || c == 0x7F){          // backspace / delete
      if(cliLen > 0){ cliLen--; Serial.print("\b \b"); }
    }else if(cliLen < CLI_BUF_LEN - 1){
      if(cliLen == 0){ Serial.print("> "); }   // prompt appears with the first character
      Serial.write(c);                         // echo as typed (most monitors do not echo locally)
      cliBuf[cliLen++] = c;
    }
  }

  // Some serial monitors send no newline or carriage return. If characters are
  // waiting and typing has stopped, run the line anyway.
  if(cliLen > 0 && millis() - cliLastCharMs > CLI_IDLE_RUN_MS){
    cliSubmit();
  }
}
