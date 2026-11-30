// spotify-lcd-lyrics - firmware para Arduino (Uno / Nano / compatibles AVR)
//
// LCD 16x2 I2C (PCF8574). Cableado: SDA -> A4, SCL -> A5, VCC -> 5V, GND -> GND
//
// El PC manda las lineas por serie (115200 baudios), una orden por linea:
//   0<texto>\n   -> fila de arriba
//   1<texto>\n   -> fila de abajo
//   L0\n / L1\n  -> apagar / encender la luz de fondo
// Si el texto pasa de 16 caracteres, la fila hace scroll sola.
// Caracteres propios: \x01 = ñ, \x02 = nota musical, \x03 = Ñ
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

#define BAUD 115200
#define COLS 16
#define MAX_TEXT 96
#define SCROLL_MS 350
#define SCROLL_PAUSE 4  // pasos quieto al principio y al final

uint8_t lcdAddr = 0x27;
LiquidCrystal_I2C *lcd;

byte charEnye[8]  = { 0b01110, 0b00000, 0b10110, 0b11001, 0b10001, 0b10001, 0b10001, 0b00000 };
byte charNote[8]  = { 0b00011, 0b00010, 0b00010, 0b00010, 0b01110, 0b11110, 0b01100, 0b00000 };
byte charEnyeM[8] = { 0b01110, 0b00000, 0b10001, 0b11001, 0b10101, 0b10011, 0b10001, 0b00000 };

struct Row {
  char text[MAX_TEXT + 1];
  uint8_t len;
  uint16_t step;
};
Row rows[2];
uint32_t lastScroll = 0;

char inBuf[MAX_TEXT + 3];
uint8_t inLen = 0;

bool probe(uint8_t addr) {
  Wire.beginTransmission(addr);
  return Wire.endTransmission() == 0;
}

void drawRow(uint8_t r, uint8_t from) {
  lcd->setCursor(0, r);
  for (uint8_t c = 0; c < COLS; c++) {
    uint8_t k = from + c;
    lcd->write(k < rows[r].len ? (uint8_t)rows[r].text[k] : ' ');
  }
}

void setRow(uint8_t r, const char *s, uint8_t n) {
  if (n > MAX_TEXT) n = MAX_TEXT;
  memcpy(rows[r].text, s, n);
  rows[r].text[n] = 0;
  rows[r].len = n;
  rows[r].step = 0;
  drawRow(r, 0);
  lastScroll = millis();
}

void handleCommand(const char *cmd, uint8_t n) {
  if (n == 0) return;
  if (cmd[0] == '0' || cmd[0] == '1') {
    setRow(cmd[0] - '0', cmd + 1, n - 1);
  } else if (cmd[0] == 'L' && n >= 2) {
    if (cmd[1] == '0') lcd->noBacklight(); else lcd->backlight();
  } else if (cmd[0] == '?') {
    Serial.println(F("LCDLYRICS READY"));
  }
}

void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      handleCommand(inBuf, inLen);
      inLen = 0;
    } else if (inLen < sizeof(inBuf) - 1) {
      inBuf[inLen++] = c;
    }
  }
}

void scrollRows() {
  if (millis() - lastScroll < SCROLL_MS) return;
  lastScroll = millis();
  for (uint8_t r = 0; r < 2; r++) {
    if (rows[r].len <= COLS) continue;
    uint16_t maxShift = rows[r].len - COLS;
    uint16_t cycle = maxShift + 2 * SCROLL_PAUSE;
    rows[r].step = (rows[r].step + 1) % cycle;
    int16_t shift = (int16_t)rows[r].step - SCROLL_PAUSE;
    if (shift < 0) shift = 0;
    if (shift > (int16_t)maxShift) shift = maxShift;
    drawRow(r, shift);
  }
}

void setup() {
  Serial.begin(BAUD);
  Wire.begin();
  // Los modulos PCF8574 vienen en 0x27 o 0x3F
  if (!probe(0x27) && probe(0x3F)) lcdAddr = 0x3F;
  lcd = new LiquidCrystal_I2C(lcdAddr, COLS, 2);
  lcd->init();
  lcd->backlight();
  lcd->createChar(1, charEnye);
  lcd->createChar(2, charNote);
  lcd->createChar(3, charEnyeM);

  const char hello0[] = "\x02 LCD Lyrics";
  const char hello1[] = "Esperando PC...";
  setRow(0, hello0, sizeof(hello0) - 1);
  setRow(1, hello1, sizeof(hello1) - 1);
  Serial.println(F("LCDLYRICS READY"));
}

void loop() {
  readSerial();
  scrollRows();
}
