#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <esp_mac.h>
#include <esp_system.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

constexpr uint8_t CHANNEL = 6;
constexpr uint32_t COMMAND_MAGIC = 0x4B563330;
constexpr uint32_t ACK_MAGIC = 0x4B564143;
constexpr uint32_t WATCHDOG_MS = 250;
constexpr uint8_t STOP = 0, ARM = 1, DRIVE = 2;

struct Packet {
  uint32_t magic, session, seq, timestamp;
  int16_t steer, throttle;
  uint8_t kind, armed;
  uint16_t reserved;
};
static_assert(sizeof(Packet) == 24, "Unexpected wire format");

// Both boards are little-endian ESP32s. No kart or motor output is configured.
uint8_t bridgeMAC[] = {0xF4,0x65,0x0B,0xC5,0x23,0x7C};
uint8_t gatewayMAC[] = {0x4C,0xC3,0x82,0x09,0x99,0x5C};
QueueHandle_t rxQueue = nullptr;
bool ready = false;

bool validAxes(int s, int t) {
  return s >= -127 && s <= 127 && t >= -127 && t <= 127;
}

bool initRadio(const char *role, const uint8_t *own, const uint8_t *remote,
               esp_now_recv_cb_t callback) {
  Serial.begin(115200);
  delay(1500);
  Serial.printf("KartVision AI | %s | v0.3.1 BENCH ONLY\n", role);
  uint8_t mac[6];
  if (esp_read_mac(mac, ESP_MAC_WIFI_STA) != ESP_OK) {
    Serial.println("ERROR: MAC read"); return false;
  }
  Serial.printf("MAC: %02X:%02X:%02X:%02X:%02X:%02X\n",
                mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
  if (memcmp(mac, own, 6)) {
    Serial.println("ERROR: Wrong board for this sketch"); return false;
  }
  if (!WiFi.mode(WIFI_STA)) { Serial.println("ERROR: STA mode"); return false; }
  WiFi.disconnect(false, false);
  delay(100);
  // Disable Wi-Fi power saving for consistent ESP-NOW bench timing.
  if (esp_wifi_set_ps(WIFI_PS_NONE) != ESP_OK) {
    Serial.println("ERROR: WiFi power-save configuration"); return false;
  }
  if (esp_wifi_set_channel(CHANNEL, WIFI_SECOND_CHAN_NONE) != ESP_OK) {
    Serial.println("ERROR: channel"); return false;
  }
  rxQueue = xQueueCreate(16, sizeof(Packet));
  if (!rxQueue || esp_now_init() != ESP_OK) {
    Serial.println("ERROR: queue or ESP-NOW"); return false;
  }
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, remote, 6);
  peer.channel = CHANNEL;
  peer.ifidx = WIFI_IF_STA;
  peer.encrypt = false;  // isolated bench test only
  if (esp_now_add_peer(&peer) != ESP_OK ||
      esp_now_register_recv_cb(callback) != ESP_OK) {
    Serial.println("ERROR: peer or receive callback"); return false;
  }
  Serial.printf("STATUS: %s READY (DISARMED)\n", role);
  return true;
}

bool armed = false, haveSession = false;
uint32_t session = 0, lastSeq = 0, lastControl = 0, lastReport = 0;
int16_t steering = 0, throttle = 0;

void neutral() {
  armed = false;
  steering = throttle = 0;
}

void onReceive(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (!info || !data || len != sizeof(Packet) ||
      memcmp(info->src_addr, bridgeMAC, 6)) return;
  Packet p;
  memcpy(&p, data, sizeof(p));
  xQueueSend(rxQueue, &p, 0);
}

void setup() {
  ready = initRadio("GATEWAY", gatewayMAC, bridgeMAC, onReceive);
}

void loop() {
  if (!ready) { delay(1000); return; }
  uint32_t now = millis();
  if (armed && now - lastControl >= WATCHDOG_MS) {
    neutral();
    Serial.println("WATCHDOG: DISARMED AND NEUTRAL");
  }

  Packet p;
  while (xQueueReceive(rxQueue, &p, 0) == pdTRUE) {
    now = millis();
    if (p.magic != COMMAND_MAGIC || p.reserved != 0 ||
        p.armed != 0 || p.kind > DRIVE || !validAxes(p.steer,p.throttle) ||
        (p.kind != DRIVE && (p.steer || p.throttle))) continue;

    bool newer = haveSession && p.session == session &&
                 (int32_t)(p.seq - lastSeq) > 0;
    if (p.kind == STOP) {
      neutral();
      // STOP also establishes a new bridge boot session.
      if (!haveSession || p.session != session || newer) {
        session = p.session;
        lastSeq = p.seq;
        haveSession = true;
      }
    } else if (newer) {
      lastSeq = p.seq;
      if (p.kind == ARM && !armed) {
        // Only explicit, neutral ARM can release the latch.
        steering = throttle = 0;
        armed = true;
        lastControl = now;
      } else if (p.kind == DRIVE && armed) {
        steering = p.steer;
        throttle = p.throttle;
        lastControl = now;
      }
    }
    Packet ack = p;
    ack.magic = ACK_MAGIC;
    ack.armed = armed ? 1 : 0;
    ack.steer = steering;
    ack.throttle = throttle;
    esp_now_send(bridgeMAC, reinterpret_cast<uint8_t*>(&ack), sizeof(ack));
  }

  if (millis() - lastReport >= 100) {
    lastReport = millis();
    Serial.printf("GATEWAY | %s | Steering: %d | Throttle: %d\n",
                  armed ? "ARMED" : "STOPPED", steering, throttle);
  }
  delay(1);
}
