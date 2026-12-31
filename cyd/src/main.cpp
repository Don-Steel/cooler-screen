// AI allowance display for the Cheap Yellow Display. It knows nothing about accounts or networks:
// the PC sends one JSON line every few seconds over USB, and this draws it.
//
//   PC -> CYD   {"hello":1}
//   CYD -> PC   {"device":"cooler-cyd","version":1,"panel":"320x240","board":<LovyanGFX board id>}
//   PC -> CYD   {"clock":"20:39","cards":[{"n":"CLAUDE","c":14251863,"p":52,"l":"5 HOURS","r":8040,"s":"week 79%","sc":5295485}, ...]}
//   CYD -> PC   {"ok":4}
// p = percent left (-1 unknown), r = seconds to reset (-1 unknown, 0 ready), s/sc = last line and its colour.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <Wire.h>
#define LGFX_USE_V1
#define LGFX_AUTODETECT
#include <LovyanGFX.hpp>

static LGFX lcd;
static LGFX_Sprite card(&lcd);

struct Card {
  char name[14] = "", label[10] = "", sub[20] = "";
  uint32_t colour = 0xFFFFFF, subColour = 0x96A0AF;
  int pct = -1;
  long reset = -1;
};
static Card cards[4];
static int count = 0;
static char clockText[8] = "--:--";
static uint32_t lastData = 0, lastDraw = 0;
static bool haveData = false;
static char line[1400];
static size_t lineLen = 0;
static bool overflow = false;
static bool capTouch = false;

static const int TOP = 26, CW = 156, CH = 103, GAP = 4;
static const uint32_t BG = 0x04070A, CARD_BG = 0x0E141C, TRACK = 0x2E3442, GREY = 0x96A0AF;

static uint32_t level(int p) { return p <= 15 ? 0xEC5454 : p <= 40 ? 0xF2B73C : 0x50CD7D; }

static void untilText(long s, char* out, size_t n) {
  if (s < 0) snprintf(out, n, "--");
  else if (s == 0) snprintf(out, n, "ready");
  else if (s >= 86400) snprintf(out, n, "%ldd %ldh", s / 86400, s % 86400 / 3600);
  else if (s >= 3600) snprintf(out, n, "%ldh %02ldm", s / 3600, s % 3600 / 60);
  else snprintf(out, n, "%ldm", s / 60 + 1);
}

static void drawHeader(bool stale) {
  lcd.setFont(&fonts::FreeSansBold9pt7b);
  lcd.setTextPadding(150);
  lcd.setTextDatum(middle_left);
  lcd.setTextColor(lcd.color888(255, 255, 255), lcd.color24to16(BG));
  lcd.drawString("AI ALLOWANCE LEFT", 6, 12);
  lcd.setTextDatum(middle_right);
  lcd.setTextPadding(110);
  lcd.setTextColor(lcd.color24to16(stale ? 0xF2B73C : 0xF0F4F8), lcd.color24to16(BG));
  lcd.drawString(stale ? "PC offline" : clockText, 314, 12);
  lcd.setTextPadding(0);
}

static void drawCard(int i, bool stale) {
  const Card& c = cards[i];
  long left = c.reset;
  if (left > 0) left = max(1L, left - (long)((millis() - lastData) / 1000));
  auto col = [](uint32_t rgb) { return lcd.color24to16(rgb); };
  card.fillSprite(col(BG));
  card.fillRoundRect(0, 0, CW, CH, 9, col(CARD_BG));
  card.setTextColor(col(c.colour));
  card.setFont(&fonts::FreeSansBold9pt7b);
  card.setTextDatum(top_left);
  card.drawString(c.name, 9, 8);

  char text[24];
  if (c.pct < 0) snprintf(text, sizeof text, "--");
  else snprintf(text, sizeof text, "%d%%", c.pct);
  card.setTextColor(col(stale ? GREY : 0xFFFFFF));
  card.setFont(&fonts::FreeSansBold18pt7b);
  card.drawString(text, 8, 28);
  card.setTextDatum(top_right);
  card.setFont(&fonts::FreeSansBold9pt7b);
  untilText(left, text, sizeof text);
  card.drawString(text, CW - 8, 30);
  card.setFont(&fonts::Font2);
  card.setTextColor(col(GREY));
  card.drawString(c.label, CW - 8, 46);

  card.fillRoundRect(9, 65, CW - 18, 10, 5, col(TRACK));
  if (c.pct > 0) card.fillRoundRect(9, 65, max(10, (CW - 18) * c.pct / 100), 10, 5, col(stale ? GREY : level(c.pct)));
  card.setTextDatum(top_left);
  card.setTextColor(col(c.subColour));
  card.drawString(c.sub, 9, 81);
  card.pushSprite(GAP / 2 + (i % 2) * (CW + GAP), TOP + (i / 2) * (CH + GAP));
}

static void drawAll() {
  bool stale = millis() - lastData > 30000;
  lastDraw = millis();
  drawHeader(stale);
  for (int i = 0; i < count; i++) drawCard(i, stale);
}

static void handle(const char* text) {
  JsonDocument doc;
  if (deserializeJson(doc, text)) {
    Serial.println("{\"error\":\"bad json\"}");
    return;
  }
  if (doc["hello"].is<int>()) {
    Serial.printf("{\"device\":\"cooler-cyd\",\"version\":1,\"panel\":\"%dx%d\",\"board\":%d,\"captouch\":%d}\n",
                  (int)lcd.width(), (int)lcd.height(), (int)lcd.getBoard(), capTouch);
    return;
  }
  JsonArray in = doc["cards"].as<JsonArray>();
  if (in.isNull()) return;
  int n = 0;
  for (JsonObject o : in) {
    if (n == 4) break;
    Card& c = cards[n++];
    strlcpy(c.name, o["n"] | "", sizeof c.name);
    strlcpy(c.label, o["l"] | "", sizeof c.label);
    strlcpy(c.sub, o["s"] | "", sizeof c.sub);
    c.colour = o["c"] | 0xFFFFFF;
    c.subColour = o["sc"] | 0x96A0AF;
    c.pct = constrain(o["p"] | -1, -1, 100);
    c.reset = o["r"] | -1L;
  }
  if (!haveData || n != count) lcd.fillScreen(lcd.color24to16(BG));
  count = n;
  strlcpy(clockText, doc["clock"] | "--:--", sizeof clockText);
  lastData = millis();
  haveData = true;
  drawAll();
  Serial.printf("{\"ok\":%d}\n", n);
}

// Two boards can carry the same screen chip but light it from different pins: the Guition 2432W328C (GPIO 27)
// has a CST816 touch chip on I2C, the Sunton 2432S028 (GPIO 21) does not. Ask before the screen library starts.
static bool findCapTouch() {
  pinMode(25, OUTPUT);
  digitalWrite(25, LOW);
  delay(10);
  digitalWrite(25, HIGH);
  delay(60);
  Wire.begin(33, 32, 100000);
  bool there = false;
  for (int i = 0; i < 5 && !there; i++) {
    Wire.beginTransmission(0x15);
    there = Wire.endTransmission() == 0;
    delay(10);
  }
  Wire.end();
  return there;
}

void setup() {
  Serial.setRxBufferSize(2048);
  Serial.begin(115200);
  capTouch = findCapTouch();
  bool found = lcd.init();
  if (!capTouch) {
    pinMode(21, OUTPUT);
    digitalWrite(21, HIGH);
  }
  if (lcd.width() < lcd.height()) lcd.setRotation(lcd.getRotation() ^ 1);
  lcd.setBrightness(200);
  lcd.fillScreen(lcd.color24to16(BG));
  card.setColorDepth(16);
  bool memory = card.createSprite(CW, CH) != nullptr;
  lcd.setFont(&fonts::FreeSansBold9pt7b);
  lcd.setTextDatum(middle_center);
  lcd.setTextColor(lcd.color888(255, 255, 255));
  lcd.drawString("Waiting for the PC...", lcd.width() / 2, lcd.height() / 2);
  Serial.printf("{\"boot\":1,\"found\":%d,\"board\":%d,\"panel\":\"%dx%d\",\"sprite\":%d}\n", found, (int)lcd.getBoard(),
                (int)lcd.width(), (int)lcd.height(), memory);
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n') {
      line[lineLen] = 0;
      if (!overflow && lineLen) handle(line);
      lineLen = 0;
      overflow = false;
    } else if (ch != '\r') {
      if (lineLen < sizeof line - 1) line[lineLen++] = ch;
      else overflow = true;
    }
  }
  if (haveData && millis() - lastDraw > 5000) drawAll();   // countdowns keep going between messages
  delay(5);
}
