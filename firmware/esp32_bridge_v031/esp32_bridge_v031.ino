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

constexpr uint32_t SEND_INTERVAL = 20, ACK_TIMEOUT = 60;
uint8_t mode = STOP;
uint32_t session, sequence = 0, lastSend = 0, lastHost = 0;
uint32_t lastAck = 0, lastReport = 0, sent = 0, acked = 0, lost = 0, rtt = 0;
bool pending = false, haveAck = false, remoteArmed = false;
int16_t steer = 0, throttle = 0, appliedS = 0, appliedT = 0;
Packet outgoing = {};
char line[48];
size_t used = 0;
bool overflow = false;

void stopLocal() {
  mode = STOP;
  steer = throttle = 0;
}

bool healthy(uint32_t now) {
  return haveAck && now - lastAck < WATCHDOG_MS;
}

void onReceive(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (!info || !data || len != sizeof(Packet) ||
      memcmp(info->src_addr, gatewayMAC, 6)) return;
  Packet p;
  memcpy(&p, data, sizeof(p));
  xQueueSend(rxQueue, &p, 0);
}

void hostLine(const char *s) {
  uint32_t now = millis();
  if (!strcmp(s, "S")) {
    lastHost = now;
    stopLocal();
  } else if (!strcmp(s, "A")) {
    lastHost = now;
    if (mode == STOP && healthy(now) && !remoteArmed) {
      steer = throttle = 0;
      mode = ARM;
    }
  } else {
    int x, y, n = 0;
    if (sscanf(s, "D,%d,%d%n", &x, &y, &n) == 2 &&
        s[n] == '\0' && validAxes(x,y)) {
      lastHost = now;
      if (mode == DRIVE) { steer = x; throttle = y; }
      else if (mode == ARM && (x || y)) stopLocal();
    } else {
      stopLocal();
    }
  }
}

void setup() {

  Serial.begin(115200);
  delay(2000);

  Serial.println();
  Serial.println("================================");
  Serial.println("KartVision AI - Bridge Startup");
  Serial.println("================================");

  Serial.println("[BOOT 01] Arduino runtime ready");

  mode = STOP;
  steer = 0;
  throttle = 0;

  Serial.println("[BOOT 02] Local state neutral");

  Serial.println("[BOOT 03] Initializing radio");

  if (!initRadio(
        "BRIDGE",
        bridgeMAC,
        gatewayMAC,
        onReceive
      )) {

    ready = false;

    Serial.println("[FAIL] Radio initialization");
    Serial.flush();

    return;
  }

  Serial.println("[BOOT 04] Radio initialized");

  Serial.println("[BOOT 05] Generating session ID");

  session = esp_random();

  Serial.printf(
    "SESSION ID: %08lX\n",
    (unsigned long)session
  );

  Serial.println("[BOOT 06] Session initialized");

  lastHost = millis();

  ready = true;

  Serial.println("[BOOT 07] Bridge initialization complete");
  Serial.println("STATUS: BRIDGE READY (DISARMED)");

  Serial.flush();
}

void loop() {
  if (!ready) { delay(1000); return; }
  // Bound serial work per iteration; newline is the framing delimiter.
  for (int i=0; i<128 && Serial.available(); ++i) {
    char c = Serial.read();
    if (c == '\n') {
      if (!overflow) { line[used] = '\0'; hostLine(line); }
      else stopLocal();
      used = 0; overflow = false;
    } else if (c != '\r') {
      if (used < sizeof(line)-1 && !overflow) line[used++] = c;
      else overflow = true;
    }
  }

  uint32_t now = millis();
  if (now - lastHost >= WATCHDOG_MS) stopLocal();

  Packet ack;
  while (xQueueReceive(rxQueue, &ack, 0) == pdTRUE) {
    now = millis();
    if (!pending || ack.magic != ACK_MAGIC || ack.session != session ||
        ack.seq != outgoing.seq || ack.timestamp != outgoing.timestamp ||
        ack.kind != outgoing.kind || ack.armed > 1 || ack.reserved ||
        !validAxes(ack.steer,ack.throttle) || now - lastSend > ACK_TIMEOUT ||
        (!ack.armed && (ack.steer || ack.throttle))) continue;
    pending = false;
    ++acked;
    rtt = now - lastSend;
    lastAck = now;
    haveAck = true;
    remoteArmed = ack.armed;
    appliedS = ack.steer;
    appliedT = ack.throttle;
    if (outgoing.kind == ARM && mode == ARM) {
      if (remoteArmed && appliedS == 0 && appliedT == 0) mode = DRIVE;
      else stopLocal();
    }
    if (outgoing.kind == DRIVE && mode == DRIVE &&
        (!remoteArmed || appliedS != outgoing.steer ||
         appliedT != outgoing.throttle)) stopLocal();
    if (outgoing.kind == STOP && remoteArmed) stopLocal();
  }
  now = millis();
  if (pending && now - lastSend >= ACK_TIMEOUT) {
    pending = false;
    ++lost;
    haveAck = false;
    stopLocal();
  }
  if (mode != STOP && !healthy(now)) stopLocal();

  // At most one outstanding application packet. Skip slots if an ACK is slow.
  if (!pending && now - lastSend >= SEND_INTERVAL) {
    outgoing = {};
    outgoing.magic = COMMAND_MAGIC;
    outgoing.session = session;
    outgoing.seq = ++sequence;
    outgoing.timestamp = now;
    outgoing.kind = mode;
    if (mode == DRIVE) {
      outgoing.steer = steer;
      outgoing.throttle = throttle;
    }
    lastSend = now;
    ++sent;
    if (esp_now_send(gatewayMAC, reinterpret_cast<uint8_t*>(&outgoing),
                     sizeof(outgoing)) == ESP_OK) pending = true;
    else {
      ++lost; haveAck = false; stopLocal();
    }
  }

  if (millis() - lastReport >= 100) {
    lastReport = millis();
    // STAT,mode,link,remoteArmed,sent,acked,lost,rtt,appliedS,appliedT
    Serial.printf("STAT,%u,%u,%u,%lu,%lu,%lu,%lu,%d,%d\n",
      (unsigned)mode, (unsigned)healthy(millis()), (unsigned)remoteArmed,
      (unsigned long)sent, (unsigned long)acked, (unsigned long)lost,
      (unsigned long)rtt, appliedS, appliedT);
  }
  delay(1);
}
