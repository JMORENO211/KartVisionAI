#include <Arduino.h>
#include <WiFi.h>
#include <esp_wifi.h>
#include <esp_mac.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

// KartVision AI v0.4.1-alpha: AP lab, not an LP2P implementation.
// No motor commands, RCD handshake, or camera handling.
constexpr uint8_t CHANNEL = 6;
constexpr char SSID[] = "P306BA985AE52D4BB20A7E0";
constexpr char LAB_PASSWORD[] = "KV44-lab-only-c83d62b7";
const uint8_t gatewayMAC[] = {0x4C,0xC3,0x82,0x09,0x99,0x5C};
const uint8_t kartMAC[] = {0xE0,0xF6,0xB5,0xA0,0x7A,0x41};
uint8_t apMAC[6] = {};
QueueHandle_t queue = nullptr;
bool ready = false;
uint32_t probes=0, auth=0, assoc=0, actions=0, other=0, lastReport=0;

struct Observation { uint8_t subtype; int8_t rssi; uint16_t algorithm; };
constexpr uint8_t PROBE = 4, AUTH = 11, ASSOC = 0, REASSOC = 2, ACTION = 13;

bool matchesSSID(const uint8_t *frame, size_t length) {
  for (size_t pos=24; pos+2<=length;) {
    const uint8_t id=frame[pos++], n=frame[pos++];
    if (n>length-pos) return false;
    if (id==0) return n==sizeof(SSID)-1 && !memcmp(frame+pos,SSID,n);
    pos+=n;
  }
  return false;
}

void onPacket(void *buffer, wifi_promiscuous_pkt_type_t type) {
  if (!buffer || type != WIFI_PKT_MGMT) return;
  const auto *p=static_cast<const wifi_promiscuous_pkt_t*>(buffer);
  if (p->rx_ctrl.rx_state != 0 || p->rx_ctrl.sig_len < 28) return;
  const uint8_t *f=p->payload;
  const size_t n=p->rx_ctrl.sig_len-4;
  if ((f[0]&0x0F)!=0 || memcmp(f+10,kartMAC,6)) return;
  uint8_t subtype=f[0]>>4;
  Observation event = {subtype, static_cast<int8_t>(p->rx_ctrl.rssi), 0};
  if (subtype==PROBE) {
    if (!matchesSSID(f,n)) return;
  } else {
    // Only watch requests to our test AP, never other networks.
    if (memcmp(f+4,apMAC,6)) return;
    if (subtype==AUTH && n>=26) event.algorithm=f[24]|(uint16_t(f[25])<<8);
  }
  xQueueSend(queue,&event,0);
}

bool check(esp_err_t result,const char *label) {
  Serial.printf("%s: %s\n",label,esp_err_to_name(result));
  return result==ESP_OK;
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("KartVision AI | v0.4.1-alpha | AP LAB ONLY");
  uint8_t mac[6];
  if (esp_read_mac(mac,ESP_MAC_WIFI_STA)!=ESP_OK || memcmp(mac,gatewayMAC,6)) {
    Serial.println("ERROR: Wrong board. Use Gateway COM6."); return;
  }
  queue=xQueueCreate(32,sizeof(Observation));
  if (!queue) { Serial.println("ERROR: Queue"); return; }
  WiFi.mode(WIFI_AP);
  if (!WiFi.softAP(SSID,LAB_PASSWORD,CHANNEL,0,1)) {
    Serial.println("ERROR: SoftAP startup"); return;
  }
  if (!check(esp_wifi_get_mac(WIFI_IF_AP,apMAC),"AP MAC READ")) {
    WiFi.softAPdisconnect(true); return;
  }
  Serial.printf("AP MAC: %02X:%02X:%02X:%02X:%02X:%02X\n",
    apMAC[0],apMAC[1],apMAC[2],apMAC[3],apMAC[4],apMAC[5]);
  wifi_promiscuous_filter_t filter={};
  filter.filter_mask=WIFI_PROMIS_FILTER_MASK_MGMT;
  if (!check(esp_wifi_set_promiscuous_filter(&filter),"MGMT FILTER") ||
      !check(esp_wifi_set_promiscuous_rx_cb(onPacket),"RX CALLBACK") ||
      !check(esp_wifi_set_promiscuous(true),"MONITOR")) {
    WiFi.softAPdisconnect(true); return;
  }
  Serial.printf("SSID: %s | CH: %u\n",SSID,CHANNEL);
  Serial.println("STANDARD WPA2 TEST: NOT LP2P-COMPATIBLE");
  Serial.println("STATUS: AP LAB READY");
  ready=true;
}

void loop() {
  if (!ready) { delay(1000); return; }
  // Report only counts and targeted management-frame metadata.
  Observation ev;
  while (xQueueReceive(queue,&ev,0)==pdTRUE) {
    switch(ev.subtype) {
      case PROBE:
        ++probes;
        if (probes==1) Serial.printf("KART PROBE MATCH | RSSI: %d\n",ev.rssi);
        break;
      case AUTH:
        ++auth;
        Serial.printf("KART AUTH REQUEST | algorithm: %u | RSSI: %d\n",ev.algorithm,ev.rssi);
        break;
      case ASSOC: case REASSOC:
        ++assoc;
        Serial.printf("KART ASSOCIATION REQUEST | subtype: %u\n",ev.subtype);
        break;
      case ACTION:
        ++actions; Serial.println("KART ACTION FRAME"); break;
      default: ++other; break;
    }
  }
  if (millis()-lastReport>=2000) {
    lastReport=millis();
    Serial.printf("LAB | Probe: %lu | Auth: %lu | Assoc: %lu | Action: %lu | Other: %lu | AP stations: %u\n",
       (unsigned long)probes,(unsigned long)auth,(unsigned long)assoc,
       (unsigned long)actions,(unsigned long)other,(unsigned)WiFi.softAPgetStationNum());
  }
  // Serial command Q disables the lab radio.
  if (Serial.available() && (Serial.read()=='Q')) {
    esp_wifi_set_promiscuous(false);
    WiFi.softAPdisconnect(true);
    ready=false;
    Serial.println("LAB STOPPED");
  }
  delay(1);
}
