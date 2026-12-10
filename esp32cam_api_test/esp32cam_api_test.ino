#include "esp_camera.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ArduinoJson.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"

const int OLED_SDA_PIN = 13;
const int OLED_SCL_PIN = 14;
const int OLED_WIDTH = 128;
const int OLED_HEIGHT = 64;

Adafruit_SSD1306 display(OLED_WIDTH, OLED_HEIGHT, &Wire, -1);
bool displayAvailable = false;

const char* WIFI_SSID = "iot";
const char* WIFI_PASSWORD = "datadata";
const char* DETECTION_API_URL = "https://esp32-cam-vd1h.onrender.com/api/detect/";
const char* DETECTION_API_KEY = "yolo_XlaIC4ag1pVoq2Z1rLYyr3CpQrffYaLX8r48DLUlBuI";

const unsigned long UPLOAD_INTERVAL_MS = 10000;
unsigned long lastUpload = 0;

void showMessage(const char* line1, const char* line2 = "") {
  if (!displayAvailable) {
    return;
  }

  display.clearDisplay();
  display.setCursor(0, 0);
  display.println(line1);
  display.println(line2);
  display.display();
}

uint8_t findOledAddress() {
  uint8_t oledAddress = 0;
  Serial.println("Scanning I2C bus...");

  for (uint8_t address = 1; address < 127; address++) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) {
      Serial.printf("I2C device found at 0x%02X\n", address);
      if (address == 0x3C || address == 0x3D) {
        oledAddress = address;
      }
    }
  }

  if (oledAddress == 0) {
    Serial.println("No SSD1306 address (0x3C or 0x3D) found.");
  }
  return oledAddress;
}

void showDetectionResult(const String& response) {
  DynamicJsonDocument document(4096);
  DeserializationError error = deserializeJson(document, response);
  if (error) {
    Serial.printf("Could not parse detection response: %s\n", error.c_str());
    showMessage("Invalid API response");
    return;
  }

  JsonArray detections = document["detections"].as<JsonArray>();
  if (detections.isNull()) {
    Serial.println("API response is missing the detections array.");
    showMessage("No prediction data");
    return;
  }

  if (!displayAvailable) {
    return;
  }

  display.clearDisplay();
  display.setCursor(0, 0);
  display.println("Prediction:");

  if (detections.size() == 0) {
    display.println("No objects found");
  } else {
    const size_t visibleCount = detections.size() < 5 ? detections.size() : 5;
    for (size_t i = 0; i < visibleCount; i++) {
      JsonObject detection = detections[i];
      const char* label = detection["label"] | "unknown";
      const float confidence = detection["confidence"] | -1.0f;
      char line[22];

      if (confidence >= 0.0f && confidence <= 1.0f) {
        const int percent = static_cast<int>(confidence * 100.0f + 0.5f);
        snprintf(line, sizeof(line), "%.13s %3d%%", label, percent);
      } else {
        snprintf(line, sizeof(line), "%.20s", label);
      }

      display.println(line);
    }

    if (detections.size() > visibleCount) {
      char more[22];
      snprintf(more, sizeof(more), "...and %u more",
               static_cast<unsigned int>(detections.size() - visibleCount));
      display.println(more);
    }
  }

  display.display();
}

void initializeCamera() {
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = 5;
  config.pin_d1 = 18;
  config.pin_d2 = 19;
  config.pin_d3 = 21;
  config.pin_d4 = 36;
  config.pin_d5 = 39;
  config.pin_d6 = 34;
  config.pin_d7 = 35;
  config.pin_xclk = 0;
  config.pin_pclk = 22;
  config.pin_vsync = 25;
  config.pin_href = 23;
  config.pin_sccb_sda = 26;
  config.pin_sccb_scl = 27;
  config.pin_pwdn = 32;
  config.pin_reset = -1;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;

  esp_err_t error = esp_camera_init(&config);
  if (error != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x\n", error);
    while (true) {
      delay(1000);
    }
  }
}

void connectToWiFi() {
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to Wi-Fi");

  unsigned long startedAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startedAt < 30000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi connection failed. Restarting...");
    ESP.restart();
  }

  Serial.print("Wi-Fi connected. ESP32 IP: ");
  Serial.println(WiFi.localIP());
}

void uploadPhoto() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("Wi-Fi disconnected; skipping upload.");
    showMessage("Wi-Fi disconnected");
    return;
  }

  camera_fb_t* frame = esp_camera_fb_get();
  if (frame == NULL) {
    Serial.println("Camera capture failed.");
    showMessage("Camera capture failed");
    return;
  }

  Serial.printf("Uploading JPEG (%u bytes)...\n", static_cast<unsigned int>(frame->len));

  HTTPClient http;
  http.setTimeout(120000);
  http.begin(DETECTION_API_URL);
  http.addHeader("Content-Type", "image/jpeg");
  http.addHeader("X-API-Key", DETECTION_API_KEY);

  int statusCode = http.POST(frame->buf, frame->len);
  esp_camera_fb_return(frame);

  if (statusCode > 0) {
    Serial.printf("Detection API HTTP status: %d\n", statusCode);
    String response = http.getString();
    Serial.println("API response:");
    Serial.println(response);
    if (statusCode == HTTP_CODE_OK) {
      showDetectionResult(response);
    } else {
      char status[22];
      snprintf(status, sizeof(status), "HTTP status: %d", statusCode);
      showMessage("Detection API error", status);
    }
  } else {
    Serial.printf("Upload failed: %s\n", http.errorToString(statusCode).c_str());
    showMessage("Upload failed");
  }

  http.end();
}

void setup() {
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
  Serial.begin(115200);
  delay(1000);

  Wire.begin(OLED_SDA_PIN, OLED_SCL_PIN);
  const uint8_t oledAddress = findOledAddress();
  if (oledAddress != 0) {
    displayAvailable = display.begin(SSD1306_SWITCHCAPVCC, oledAddress);
  }
  if (displayAvailable) {
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    showMessage("Starting...");
  } else {
    Serial.println("SSD1306 initialization failed; continuing without display.");
  }

  initializeCamera();
  connectToWiFi();

  showMessage("Camera ready", "Sending image...");
  uploadPhoto();
  lastUpload = millis();
}

void loop() {
  if (millis() - lastUpload >= UPLOAD_INTERVAL_MS) {
    lastUpload = millis();
    showMessage("Sending image...");
    uploadPhoto();
  }
  delay(10);
}
