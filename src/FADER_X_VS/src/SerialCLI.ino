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
static boolean cliHeartbeatOn = false;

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

  Serial.println("fader  ch   pos   raw  state     pins");
  for(byte i = 0; i < 8; i++){
    Fader *f = cliFaders[i];
    Serial.printf("  %i   %3i  %4i  %4i  %-8s  %2i/%-2i%s\n",
      i + 1, f->getChannel(), f->getPositionTrimmed(), f->getRawPosition(),
      cliModeName(f->getMode()), f->getMotorPinA(), f->getMotorPinB(),
      f->isTesting() ? "  [test]" : "");
  }
  Serial.println("------------------------");
}

static void cliHelp(){
  Serial.println("commands:");
  Serial.println("  status              dump firmware, network and fader state");
  Serial.println("  heartbeat on|off    one status line every 10 s (off at boot)");
  Serial.println("  help                this list");
}

// Called from serialHeartbeat() every 10 s.
void serialCLIHeartbeat(){
  if(cliHeartbeatOn){ cliStatusLine(); }
}

static void cliRun(char *line){
  char *cmd = strtok(line, " \t");
  if(!cmd){ return; }
  for(char *p = cmd; *p; p++){ *p = tolower(*p); }

  if(!strcmp(cmd, "status")){
    cliStatus();

  }else if(!strcmp(cmd, "heartbeat")){
    char *arg = strtok(NULL, " \t");
    if(arg && !strcasecmp(arg, "on")){ cliHeartbeatOn = true; }
    else if(arg && !strcasecmp(arg, "off")){ cliHeartbeatOn = false; }
    else{ Serial.println("usage: heartbeat on|off"); return; }
    Serial.printf("heartbeat %s\n", cliHeartbeatOn ? "on" : "off");

  }else if(!strcmp(cmd, "help") || !strcmp(cmd, "?")){
    cliHelp();

  }else{
    Serial.printf("unknown command '%s' (try: help)\n", cmd);
  }
}

// Non-blocking: collects characters until newline, then runs the line.
void serialCLILoop(){
  while(Serial.available() > 0){
    char c = Serial.read();

    if(c == '\n' || c == '\r'){
      if(cliLen > 0){
        cliBuf[cliLen] = 0;
        cliLen = 0;
        cliRun(cliBuf);
      }
    }else if(cliLen < CLI_BUF_LEN - 1){
      cliBuf[cliLen++] = c;
    }
  }
}
