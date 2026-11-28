void newSettings(){
#ifdef FADER_DEBUG
  Serial.printf("[dbg %lu] newSettings() - zeroes all fader targets\n", millis());
#endif
  Serial.println("===============================");

  versionMajor = EEPROM.read(8);
  versionMinor = EEPROM.read(9);
  versionSub = EEPROM.read(10);

  EEPROM.get(14, globalMessageWaitMillis);
  globalTouchSensitivity = EEPROM.read(22);
  globalMode = EEPROM.read(24);
  globalMotorMinSpeed = EEPROM.read(16);
  globalMotorSpeedScale = EEPROM.read(17);
  EEPROM.get(18, globalMotorFrequency);
  globalMotherboardRevision = EEPROM.read(21);

  globalMIDIPageControl = EEPROM.read(29);
  if(globalMIDIPageControl>1){
    globalMIDIPageControl = 1;
  }
  globalMIDIPageChannel = EEPROM.read(30);
  if(globalMIDIPageChannel>16){
    globalMIDIPageChannel = 1;
  }
  globalOSCPageControl = EEPROM.read(31);
  if(globalOSCPageControl>1){
    globalOSCPageControl = 1;
  }

  for(byte i=0; i<32; i++){
    globalFaderChannels[i] = EEPROM.read(66+i);
  }
  for(byte i=0; i<255; i++){
    globalFaderTargets[i] = 0;
  }
  
  globalRotated = EEPROM.read(20)==1;
  if(globalRotated){
    fader1.setup(7);
    fader2.setup(6);
    fader3.setup(5);
    fader4.setup(4);
    fader5.setup(3);
    fader6.setup(2);
    fader7.setup(1);
    fader8.setup(0);
  }else{
    fader1.setup(0);
    fader2.setup(1);
    fader3.setup(2);
    fader4.setup(3);
    fader5.setup(4);
    fader6.setup(5);
    fader7.setup(6);
    fader8.setup(7);
  }

  proLabel(0, 0, fader1.channel);
  proLabel(1, 0, fader2.channel);
  proLabel(2, 0, fader3.channel);
  proLabel(3, 0, fader4.channel);
  proLabel(4, 0, fader5.channel);
  proLabel(5, 0, fader6.channel);
  proLabel(6, 0, fader7.channel);
  proLabel(7, 0, fader8.channel);

  delay(10);

  fader1.setTargetToCurrentPosition();
  fader2.setTargetToCurrentPosition();
  fader3.setTargetToCurrentPosition();
  fader4.setTargetToCurrentPosition();
  fader5.setTargetToCurrentPosition();
  fader6.setTargetToCurrentPosition();
  fader7.setTargetToCurrentPosition();
  fader8.setTargetToCurrentPosition();

  

  // MIDI
  midi.listenChannel = EEPROM.read(62);
  midi.sendChannel = EEPROM.read(63);

  // QLab
  qlab.maximumVolume = EEPROM.read(128);
  qlab.minimumVolume = EEPROM.read(129);
  
  if(EEPROM.read(130)==0){
    qlab.midiEnabled = false;
  }else{
    qlab.midiEnabled = true;
  }
  
  if(EEPROM.read(131)==0){
    qlab.autoMidi = false;
  }else{
    qlab.autoMidi = true;
  }

  qlab.passcode[0] = EEPROM.read(132);
  qlab.passcode[1] = EEPROM.read(133);
  qlab.passcode[2] = EEPROM.read(134);
  qlab.passcode[3] = EEPROM.read(135);
  qlab.passcode[4] = EEPROM.read(136);
  qlab.passcode[5] = EEPROM.read(137);
  qlab.passcode[6] = EEPROM.read(138);
  qlab.passcode[7] = EEPROM.read(139);

  // Eos
  if(eos.connected){
    eos.eosClient.close();
  }
  eos.connected = false;
  eos.faderBank = EEPROM.read(140);
  eos.faderCount = EEPROM.read(141);

  x32.xTarget = EEPROM.read(150);

  // sACN
  sacnRxEnable = EEPROM.read(151);
  if(sacnRxEnable > 1) sacnRxEnable = 1;
  sacnTxEnable = EEPROM.read(152);
  if(sacnTxEnable > 1) sacnTxEnable = 1;
  sacnUniverse = EEPROM.read(153);
  if(sacnUniverse < 1) sacnUniverse = 1;
  sacnPriority = EEPROM.read(154);
  if(sacnPriority < 1 || sacnPriority > 200) sacnPriority = 100;
  sacn.universe = sacnUniverse;
  sacn.priority = sacnPriority;
  sacn.rxEnable = sacnRxEnable;
  sacn.txEnable = sacnTxEnable;

  // Raw OSC settings (EEPROM 190-210) and the OSC page-control port (193)
  rawosc.rxEnable = EEPROM.read(190) ? 1 : 0;
  rawosc.txEnable = EEPROM.read(191) ? 1 : 0;
  rawosc.format = EEPROM.read(192);
  if(rawosc.format > 2) rawosc.format = 0;
  for(byte i=0; i<16; i++){
    rawosc.prefix[i] = EEPROM.read(195 + i);
  }
  rawosc.prefix[16] = 0;
  if(rawosc.prefix[0] != '/' || strlen(rawosc.prefix) < 2){
    strcpy(rawosc.prefix, "/fader");   // unwritten or corrupt EEPROM
  }
  EEPROM.get(193, globalOSCPagePort);
  if(globalOSCPagePort == 0 || globalOSCPagePort == 0xFFFF){
    globalOSCPagePort = 29979;
  }

  // Net
  net.loadEEPROM();
  net.setup();
  
  // Release every protocol socket first: a mode left bound can hold a port the next one needs.
  rawosc.stop();
  qlab.stop();
  x32.stop();
  digico.stop();

  if(globalMode==OP_Midi || globalMode==OP_Midi_NoMotor){
    midi.setup();
    
  }else if(globalMode==OP_QLab){
    qlab.setup();
    
  }else if(globalMode==OP_Eos){
    eos.setup();
    
  }else if(globalMode==OP_X32 || globalMode==OP_XAIR){
    x32.setup();
    
  }else if(globalMode==OP_DiGiCo){
    digico.setup();

  }else if(globalMode==OP_sACN){
    sacn.setup();

  }else if(globalMode==OP_OSC){
    rawosc.setup();

  }
  
  if(globalFirstBoot){
    globalMode = EEPROM.read(24);
  }else{
    // Run the startup dance after a settings change; danceLoop() then restores EEPROM[24].
    // This was the literal 11, which became OP_sACN and so skipped the dance and the restore.
    globalMode = OP_Dance;
  }
  globalFirstBoot = false;
  unpauseAllFaders();
  globalLastBoot = millis();
  
  Serial.println("===============================");

}

void resetNetStatic(){ //this is the IP that gets reset when the reset static is pressed
  EEPROM.write(32, 1); // Ethernet Mode
  
  EEPROM.write(34, 192); // Static IP
  EEPROM.write(35, 168); // Static IP
  EEPROM.write(36, 1);   // Static IP
  EEPROM.write(37, 130); // Static IP (default 192.168.1.130, the upstream factory address)

  EEPROM.write(38, 255); // Subnet Mask
  EEPROM.write(39, 255); // Subnet Mask
  EEPROM.write(40, 255); // Subnet Mask
  EEPROM.write(41, 0);   // Subnet Mask

  EEPROM.write(42, 192); // Gateway (on the same /24 as the static IP)
  EEPROM.write(43, 168); // Gateway
  EEPROM.write(44, 1);   // Gateway
  EEPROM.write(45, 1);   // Gateway
}
void resetNetDHCP(){
  EEPROM.write(32, 2); // Ethernet Mode
}



void factoryReset(){
  EEPROM.write(0, 'F');
  EEPROM.write(1, 'A');
  EEPROM.write(2, 'D');
  EEPROM.write(3, 'E');
  EEPROM.write(4, 'R');
  EEPROM.write(5, '_');
  EEPROM.write(6, '8');
  EEPROM.write(7, 0);

  EEPROM.write(8, MAJOR);
  EEPROM.write(9, SUBVERSION);
  EEPROM.write(10, PATCH);

  EEPROM.put(14, defaultMessageWaitMillis); // Message wait (16 bit)
  EEPROM.write(16, defaultMotorMinSpeed); // Motor Min Speed
  EEPROM.write(17, defaultMotorScaleFactor); // Motor Scale Factor
  EEPROM.put(18, defaultMotorFrequency); // Motor Drive Frequency
  EEPROM.write(20, 0); // Rotated

  EEPROM.write(29, 1); // MIDI Page Swap Enable
  EEPROM.write(30, 1); // MIDI Page Swap Channel
  EEPROM.write(31, 1); // OSC Page Swap Enable
  
  // Board: keep a valid stored board (1-4) across a reset; a never-programmed unit (anything else,
  // e.g. 0xFF) becomes 4 = dpx faders v0.5. Touch sensitivity follows the board: boards 2 and up
  // (including 3 = V1.8+ and 4 = dpx faders v0.5) use 16, the original board 1 uses 128. Before this,
  // a virgin unit fell through to 128, which is far too insensitive for the 0.5 board.
  byte mb = EEPROM.read(21);
  if(mb < 1 || mb > 4){
    mb = 4;
    EEPROM.write(21, mb); // Motherboard Revision (4 = dpx faders v0.5; 3 = upstream V1.8+, same pins and behavior)
  }
  EEPROM.write(22, mb >= 2 ? 16 : 128); // Touch Sensitivity

  EEPROM.write(24, 1); // Op Mode

  resetNetStatic();

  EEPROM.put(46, 53001); // Port (16 bit)

  EEPROM.write(48, 192); // Destination IP
  EEPROM.write(49, 168); // Destination IP
  EEPROM.write(50, 1);   // Destination IP
  EEPROM.write(51, 120); // Destination IP

  EEPROM.put(52, 53000); // Destination Port (16 bit)

  EEPROM.write(54, 0);   // LED Enable
  EEPROM.write(55, 0);   // Page 1 LED Hue
  EEPROM.write(56, 85);  // Page 2 LED Hue
  EEPROM.write(57, 170); // Page 3 LED Hue
  EEPROM.write(58, 200); // Page 4 LED Hue
  EEPROM.write(59, 200); // LED Brightness

  EEPROM.write(62, 1); // MIDI Listen
  EEPROM.write(63, 1); // MIDI Send

  for(byte i=0; i<32; i++){
    EEPROM.write(66+i, i+1);
  }

  EEPROM.write(128, 12); // QLab Max Volume
  EEPROM.write(129, 60); // QLab Min Volume
  EEPROM.write(130, 0); // QLab MIDI Enable
  EEPROM.write(131, 0); // QLab MIDI Switch
  EEPROM.write(132, '5'); // QLab Passcode Char 1
  EEPROM.write(133, '3'); // QLab Passcode Char 2
  EEPROM.write(134, '5'); // QLab Passcode Char 3
  EEPROM.write(135, '3'); // QLab Passcode Char 4
  EEPROM.write(136, 0); // QLab Passcode Char 5
  EEPROM.write(137, 0); // QLab Passcode Char 6
  EEPROM.write(138, 0); // QLab Passcode Char 7
  EEPROM.write(139, 0); // QLab Passcode Char 8

  EEPROM.write(140, 1); // ETC Eos Fader Bank
  EEPROM.write(141, 40); // ETC Eos Fader Count

  EEPROM.write(151, 1);   // sACN RX Enable (default on)
  EEPROM.write(152, 0);   // sACN TX Enable (default off)
  EEPROM.write(153, 1);   // sACN Universe
  EEPROM.write(154, 100); // sACN Priority

  // Raw OSC mode (EEPROM 190-210): rx on, tx on, format float 0-1, page port 29979, prefix "/fader"
  EEPROM.write(190, 1);
  EEPROM.write(191, 1);
  EEPROM.write(192, 0);
  EEPROM.put(193, (uint16_t)29979);
  const char *defaultPrefix = "/fader";
  for(byte i=0; i<16; i++){
    EEPROM.write(195 + i, i < strlen(defaultPrefix) ? defaultPrefix[i] : 0);
  }
  // Fader wiper calibration (EEPROM 155-186): stock range for all 8 faders
  for(byte i=0; i<8; i++){
    EEPROM.put(155 + 4*i, (uint16_t)300);
    EEPROM.put(157 + 4*i, (uint16_t)3900);
  }

  Serial.println("Reset to Factory settings");
}
