  #include "Net.h"
#include <QNEthernet.h>
#include <EEPROM.h>
using namespace qindesign::network;

extern EthernetServer globalWebServer;
extern EthernetUDP globalUDP;
extern void changePage(byte p);
extern Net net;

void Net::setup(){
  Ethernet.macAddress(this->macAddress);

  Ethernet.onLinkState([](bool state) {
    Serial.print("Ethernet Link state changed to ");
    Serial.println(state ? "ON":"OFF");
    randomSeed(millis()); 
    net.linkOn = state;
    
  });

  Ethernet.onAddressChanged([]() {
    Serial.println("Ethernet Address changed");
  });

  Serial.println("Beginning Ethernet");

  if(Ethernet.begin()){

    if(this->netMode == 2){
      if (!Ethernet.waitForLocalIP(5000)) {
        Serial.println("Unable to connect with DHCP");
        Serial.print("Changing to Static IP ");
        Serial.println(this->IP_Static);
        Ethernet.begin(this->IP_Static, this->IP_Subnet, this->IP_Gateway);
        
      } else{
        Serial.println("Connected via DHCP");
       // Serial.println(this->IP_Static);
        Serial.println(Ethernet.localIP());

       //IP_SelfPort
  
      }
    }else{
      Serial.print("Setting Static IP ");
      Serial.println(this->IP_Static);
      Ethernet.begin(this->IP_Static, this->IP_Subnet, this->IP_Gateway);
    }

    delay(100);

    globalWebServer.begin();
    Serial.println("Started Web Server");
    
    // OSC page-control port (default 29979, editable in the web UI). In raw OSC mode /page is
    // also accepted on the Receive Port, so skip this socket if both are the same port.
    extern unsigned short globalOSCPagePort;
    extern byte globalMode;
    globalUDP.stop();
    if(!(globalMode == 12 && this->IP_SelfPort == globalOSCPagePort)){
      globalUDP.setReceiveQueueCapacity(16);   // default queue holds 1 packet
      globalUDP.begin(globalOSCPagePort);
      Serial.print("Started OSC page server :");
      Serial.println(globalOSCPagePort);
    }
    
  }

  
}

extern EthernetUDP globalUDP;
extern byte globalPage;
extern byte globalMode;
extern byte globalOSCPageControl;
extern QLab qlab;
extern void channelUpdateAll();
char udpBuf[Ethernet.mtu() - 20 - 8];

extern void serveGET(EthernetClient client);

void Net::loop(){
  EthernetClient webClient = globalWebServer.available();

  if(webClient){
    serveGET(webClient);
    //webClient.flush();
    delay(1);
    webClient.closeOutput();
  }
  
  // parsePacket() returns -1 when nothing has arrived (0 for an empty packet). A bare truth test
  // treated -1 as "packet" and re-read the stale buffer on every pass, replaying the last /page
  // message forever (it pinned the page and overrode page changes from any other source).
  // Drain what has arrived (capped so a flood cannot stall the fader loops). Packets are read even
  // when page control is off so the queue never fills with stale data.
  for(byte n = 0; n < 16; n++){
    int udpPacketSize = globalUDP.parsePacket();
    if(udpPacketSize <= 0){ break; }
    if(globalOSCPageControl>0 && udpPacketSize<=(int)sizeof(udpBuf)){
      globalUDP.read(udpBuf, udpPacketSize);
      OSCMessage msg(udpBuf, udpPacketSize);
      if(msg.getAddress()=="/page"){
        byte p = msg.getInt(0);
        if(p==1 || p==2 || p==3 || p==4){
          changePage(p);
        }
      }
    }
  }
  
}

void Net::loadEEPROM(){
  this->netMode = EEPROM.read(32);
  IP_Static = {EEPROM.read(34), EEPROM.read(35), EEPROM.read(36), EEPROM.read(37)};
  IP_Subnet = {EEPROM.read(38), EEPROM.read(39), EEPROM.read(40), EEPROM.read(41)};
  IP_Gateway = {EEPROM.read(42), EEPROM.read(43), EEPROM.read(44), EEPROM.read(45)};
  IP_Destination = {EEPROM.read(48), EEPROM.read(49), EEPROM.read(50), EEPROM.read(51)};

  EEPROM.get(46, IP_SelfPort);
  EEPROM.get(52, IP_DestinationPort);

  Serial.println("Network EEPROM Load OK");
}

byte Net::getIP_Static(byte i){
  return IP_Static[i];
}
byte Net::getIP_Subnet(byte i){
  return IP_Subnet[i];
}
byte Net::getIP_Gateway(byte i){
  return IP_Gateway[i];
}
byte Net::getIP_Destination(byte i){
  return IP_Destination[i];
}
byte Net::getMAC(byte i){
  return macAddress[i];
}
unsigned short Net::getIP_SelfPort(){
  return IP_SelfPort;
}
unsigned short Net::getIP_DestinationPort(){
  return IP_DestinationPort;
}
