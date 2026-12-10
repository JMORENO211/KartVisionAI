
#include <WiFi.h>
#include <esp_wifi.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>

// KartVision AI - Phase 4.4.1
// Firmware: v0.4.0-alpha
// Passive Kart Discovery

const uint8_t channels[] = {1, 6, 11};

uint8_t channelIndex = 0;
unsigned long lastHop = 0;
unsigned long lastReport = 0;
unsigned long detected = 0;

bool ready = false;

struct Probe {
    uint8_t mac[6];
    int8_t rssi;
    uint8_t channel;
    char networkType;
};

QueueHandle_t probeQueue = nullptr;

bool isHexCharacter(uint8_t c) {
    return (c >= '0' && c <= '9') ||
           (c >= 'A' && c <= 'F') ||
           (c >= 'a' && c <= 'f');
}

void packetHandler(
    void* buffer,
    wifi_promiscuous_pkt_type_t type
) {
    if (type != WIFI_PKT_MGMT || !buffer) {
        return;
    }

    const wifi_promiscuous_pkt_t* packet =
        static_cast<const wifi_promiscuous_pkt_t*>(buffer);

    if (packet->rx_ctrl.rx_state != 0) {
        return;
    }

    const uint8_t* frame = packet->payload;
    int length = packet->rx_ctrl.sig_len - 4;

    if (length < 26) {
        return;
    }

    // Inspect probe requests only.
    if ((frame[0] & 0xFC) != 0x40) {
        return;
    }

    int offset = 24;

    while (offset + 2 <= length) {
        uint8_t id = frame[offset];
        uint8_t size = frame[offset + 1];

        offset += 2;

        if (offset + size > length) {
            return;
        }

        if (id == 0 && size == 23) {
            char prefix = frame[offset];

            if (prefix != 'G' && prefix != 'P') {
                return;
            }

            for (int i = 1; i < size; i++) {
                if (!isHexCharacter(frame[offset + i])) {
                    return;
                }
            }

            Probe result = {};

            memcpy(result.mac, frame + 10, 6);

            result.rssi = packet->rx_ctrl.rssi;
            result.channel = packet->rx_ctrl.channel;
            result.networkType = prefix;

            xQueueSend(probeQueue, &result, 0);

            return;
        }

        offset += size;
    }
}

void setup() {
    Serial.begin(115200);
    delay(1500);

    Serial.println("============================");
    Serial.println("KartVision AI");
    Serial.println("Firmware: 0.4.0-alpha");
    Serial.println("Mode: PASSIVE KART DISCOVERY");
    Serial.println("============================");

    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(false);
    WiFi.disconnect();

    delay(200);

    probeQueue = xQueueCreate(32, sizeof(Probe));

    if (probeQueue == nullptr) {
        Serial.println("ERROR: Queue creation");
        return;
    }

    wifi_promiscuous_filter_t filter = {};

    filter.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT;

    if (esp_wifi_set_promiscuous_filter(&filter) != ESP_OK ||
        esp_wifi_set_promiscuous_rx_cb(packetHandler) != ESP_OK ||
        esp_wifi_set_channel(
            channels[0],
            WIFI_SECOND_CHAN_NONE
        ) != ESP_OK ||
        esp_wifi_set_promiscuous(true) != ESP_OK) {

        Serial.println("ERROR: WiFi initialization");
        return;
    }

    ready = true;

    Serial.println("STATUS: DISCOVERY READY");
    Serial.println("Scanning channels 1, 6 and 11");
}

void loop() {
    if (!ready) {
        delay(1000);
        return;
    }

    Probe result;

    while (xQueueReceive(
        probeQueue, &result, 0
    ) == pdTRUE) {

        detected++;

        Serial.printf(
            "KART CANDIDATE | MAC: "
            "%02X:%02X:%02X:%02X:%02X:%02X"
            " | CH: %u | RSSI: %d dBm"
            " | Network: %c\n",
            result.mac[0],
            result.mac[1],
            result.mac[2],
            result.mac[3],
            result.mac[4],
            result.mac[5],
            result.channel,
            result.rssi,
            result.networkType
        );
    }

    if (millis() - lastHop >= 400) {
        lastHop = millis();

        channelIndex = (channelIndex + 1) % 3;

        if (esp_wifi_set_channel(
            channels[channelIndex],
            WIFI_SECOND_CHAN_NONE
        ) != ESP_OK) {
            Serial.println("WARNING: Channel change failed");
        }
    }

    if (millis() - lastReport >= 5000) {
        lastReport = millis();

        Serial.printf(
            "SCANNING | Candidate probes: %lu\n",
            detected
        );
    }

    delay(1);
}
