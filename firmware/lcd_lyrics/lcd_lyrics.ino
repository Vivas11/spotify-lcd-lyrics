// spotify-lcd-lyrics - firmware para Arduino (Uno / Nano / compatibles AVR)
//
// LCD 16x2 I2C (PCF8574). Cableado: SDA -> A4, SCL -> A5, VCC -> 5V, GND -> GND
// Teclado 4x4 (opcional): 8 cables a pines libres (D2-D13, A0-A3). Los pines se
// averiguan con la calibracion (orden "C") y se guardan en la EEPROM.
//
// PC -> Arduino (115200 baudios), una orden por linea:
//   0<texto>\n   -> fila de arriba      1<texto>\n -> fila de abajo
//   L0\n / L1\n  -> apagar / encender la luz de fondo
//   U<f><cc>\n   -> cursor subrayado en fila f, columna cc (karaoke). U-\n lo quita
//   G<n><16 hex>\n -> redefinir el caracter propio n (0-7) con 8 filas de 5 bits
//   C\n          -> calibrar el teclado
//   ?\n          -> el Arduino responde "LCDLYRICS READY"
// Arduino -> PC (tecla = 0-9, A-D, *, #):
//   P<tecla>\n   -> se pulso      R<tecla>\n -> se solto
//   H<tecla>\n   -> sigue pulsada (a los 600 ms y luego cada 250 ms)
// Si el texto pasa de 16 caracteres, la fila hace scroll sola.
// Caracteres propios: \x01 = ñ, \x02 = nota, \x03 = Ñ, \x04-\x07 = barra 1/5..4/5
#include <Wire.h>
#include <EEPROM.h>
#include <LiquidCrystal_I2C.h>

#define BAUD 115200
#define COLS 16
#define MAX_TEXT 96
#define SCROLL_MS 350
#define SCROLL_PAUSE 4  // pasos quieto al principio y al final
#define EEPROM_MAGIC 0x4B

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
int8_t curRow = -1;  // cursor de karaoke (-1 = apagado)
uint8_t curCol = 0;

void placeCursor() {
  if (curRow >= 0) lcd->setCursor(curCol, curRow);
}

char inBuf[MAX_TEXT + 3];
uint8_t inLen = 0;

// ------------------------------------------------------------- teclado ---
const char KEYS[4][4] = {
  { '1', '2', '3', 'A' },
  { '4', '5', '6', 'B' },
  { '7', '8', '9', 'C' },
  { '*', '0', '#', 'D' },
};
// Por defecto: la conexion de la mayoria de tutoriales (filas D9-D6, columnas D5-D2)
uint8_t rowPins[4] = { 9, 8, 7, 6 };
uint8_t colPins[4] = { 5, 4, 3, 2 };
// Pines que se prueban al calibrar (D0/D1 son el USB y A4/A5 el LCD)
const uint8_t CANDIDATES[] = { 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, A0, A1, A2, A3 };
const uint8_t N_CAND = sizeof(CANDIDATES);

#define HOLD_MS 600
#define REPEAT_MS 250
char lastKey = 0;
uint32_t keyChangedAt = 0, pressedAt = 0, lastRepeat = 0;
bool held = false;

void sendKey(char kind, char k) {
  Serial.print(kind);
  Serial.println(k);
}

void keypadIdle() {
  for (uint8_t i = 0; i < 4; i++) {
    pinMode(rowPins[i], INPUT_PULLUP);
    pinMode(colPins[i], INPUT_PULLUP);
  }
}

void loadKeypad() {
  if (EEPROM.read(0) != EEPROM_MAGIC) return;
  for (uint8_t i = 0; i < 4; i++) {
    rowPins[i] = EEPROM.read(1 + i);
    colPins[i] = EEPROM.read(5 + i);
  }
}

char scanKeypad() {
  char found = 0;
  for (uint8_t r = 0; r < 4 && !found; r++) {
    pinMode(rowPins[r], OUTPUT);
    digitalWrite(rowPins[r], LOW);
    delayMicroseconds(10);
    for (uint8_t c = 0; c < 4; c++) {
      if (digitalRead(colPins[c]) == LOW) { found = KEYS[r][c]; break; }
    }
    pinMode(rowPins[r], INPUT_PULLUP);
  }
  return found;
}

void pollKeypad() {
  static uint32_t lastScan = 0;
  if (millis() - lastScan < 10) return;
  lastScan = millis();
  char k = scanKeypad();
  uint32_t now = millis();
  if (k != lastKey && now - keyChangedAt > 40) {  // antirrebote
    keyChangedAt = now;
    if (lastKey) sendKey('R', lastKey);
    lastKey = k;
    if (k) {
      sendKey('P', k);
      pressedAt = now;
      held = false;
    }
  } else if (k && k == lastKey) {
    if (!held && now - pressedAt >= HOLD_MS) {
      held = true;
      lastRepeat = now;
      sendKey('H', k);
    } else if (held && now - lastRepeat >= REPEAT_MS) {
      lastRepeat = now;
      sendKey('H', k);
    }
  }
}

// Busca dos pines unidos (una tecla pulsada). Devuelve false si no hay ninguno.
bool findPair(uint8_t &a, uint8_t &b) {
  for (uint8_t i = 0; i < N_CAND; i++) pinMode(CANDIDATES[i], INPUT_PULLUP);
  delayMicroseconds(50);
  // Pines que ya estan en LOW sin tocar nada (p. ej. D13 con el LED en un Nano) se ignoran
  uint16_t stuck = 0;
  for (uint8_t j = 0; j < N_CAND; j++)
    if (digitalRead(CANDIDATES[j]) == LOW) stuck |= (1u << j);
  bool ok = false;
  for (uint8_t i = 0; i < N_CAND && !ok; i++) {
    if (stuck & (1u << i)) continue;
    pinMode(CANDIDATES[i], OUTPUT);
    digitalWrite(CANDIDATES[i], LOW);
    delayMicroseconds(20);
    for (uint8_t j = 0; j < N_CAND; j++) {
      if (j == i || (stuck & (1u << j))) continue;
      if (digitalRead(CANDIDATES[j]) == LOW) { a = CANDIDATES[i]; b = CANDIDATES[j]; ok = true; break; }
    }
    pinMode(CANDIDATES[i], INPUT_PULLUP);
  }
  return ok;
}

void lcdMsg(const char *l0, const char *l1);

// Espera a que se pulse (y suelte) una tecla; devuelve los dos pines.
bool waitKey(char label, uint8_t &a, uint8_t &b) {
  char l1[17];
  snprintf(l1, sizeof(l1), "Pulsa la tecla %c", label);
  lcdMsg("Calibrar teclado", l1);
  uint32_t start = millis();
  uint8_t x, y;
  while (true) {
    if (millis() - start > 30000) return false;
    if (findPair(x, y)) {
      delay(30);
      if (findPair(a, b) && ((a == x && b == y) || (a == y && b == x))) break;
    }
  }
  lcdMsg("  OK, suelta...", "");
  uint32_t released = millis();
  while (millis() - released < 150) {
    if (findPair(x, y)) released = millis();
  }
  return true;
}

uint8_t common(uint8_t a1, uint8_t b1, uint8_t a2, uint8_t b2) {
  if (a1 == a2 || a1 == b2) return a1;
  if (b1 == a2 || b1 == b2) return b1;
  return 255;
}

void calibrate() {
  // Fila 1: teclas 1 2 3 A (comparten el pin de la fila 1, cada una una columna)
  // Columna 1: teclas 4 7 * (comparten el pin de la columna 1)
  const char seq[] = { '1', '2', '3', 'A', '4', '7', '*' };
  curRow = -1;
  lcd->noCursor();
  uint8_t pa[7], pb[7];
  for (uint8_t i = 0; i < 7; i++) {
    if (!waitKey(seq[i], pa[i], pb[i])) {
      lcdMsg("Calibracion", "cancelada");
      Serial.println(F("KEYPAD ERROR timeout"));
      keypadIdle();
      return;
    }
  }
  uint8_t r0 = common(pa[0], pb[0], pa[1], pb[1]);
  uint8_t c0 = (pa[0] == r0) ? pb[0] : pa[0];
  uint8_t newRows[4], newCols[4];
  newRows[0] = r0;
  bool ok = r0 != 255;
  for (uint8_t i = 0; i < 4 && ok; i++) {
    if (pa[i] != r0 && pb[i] != r0) ok = false;
    newCols[i] = (pa[i] == r0) ? pb[i] : pa[i];
  }
  for (uint8_t i = 4; i < 7 && ok; i++) {
    if (pa[i] != c0 && pb[i] != c0) ok = false;
    newRows[i - 3] = (pa[i] == c0) ? pb[i] : pa[i];
  }
  // Los 8 pines tienen que ser distintos
  for (uint8_t i = 0; i < 8 && ok; i++)
    for (uint8_t j = i + 1; j < 8 && ok; j++) {
      uint8_t p = i < 4 ? newRows[i] : newCols[i - 4];
      uint8_t q = j < 4 ? newRows[j] : newCols[j - 4];
      if (p == q) ok = false;
    }
  if (!ok) {
    lcdMsg("Error: teclas", "no cuadran");
    Serial.println(F("KEYPAD ERROR mismatch"));
    keypadIdle();
    return;
  }
  EEPROM.update(0, EEPROM_MAGIC);
  for (uint8_t i = 0; i < 4; i++) {
    rowPins[i] = newRows[i];
    colPins[i] = newCols[i];
    EEPROM.update(1 + i, newRows[i]);
    EEPROM.update(5 + i, newCols[i]);
  }
  keypadIdle();
  Serial.print(F("KEYPAD OK rows="));
  for (uint8_t i = 0; i < 4; i++) { Serial.print(rowPins[i]); Serial.print(i < 3 ? ',' : ' '); }
  Serial.print(F("cols="));
  for (uint8_t i = 0; i < 4; i++) { Serial.print(colPins[i]); if (i < 3) Serial.print(','); }
  Serial.println();
  lcdMsg("Teclado listo!", "");
}

// ----------------------------------------------------------------- LCD ---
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
  placeCursor();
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

void lcdMsg(const char *l0, const char *l1) {
  setRow(0, l0, strlen(l0));
  setRow(1, l1, strlen(l1));
}

uint8_t hexVal(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return 0;
}

void handleCommand(const char *cmd, uint8_t n) {
  if (n == 0) return;
  if (cmd[0] == '0' || cmd[0] == '1') {
    setRow(cmd[0] - '0', cmd + 1, n - 1);
  } else if (cmd[0] == 'L' && n >= 2) {
    if (cmd[1] == '0') lcd->noBacklight(); else lcd->backlight();
  } else if (cmd[0] == 'G' && n >= 18 && cmd[1] >= '0' && cmd[1] <= '7') {
    byte glyph[8];
    for (uint8_t i = 0; i < 8; i++) glyph[i] = (hexVal(cmd[2 + 2 * i]) << 4) | hexVal(cmd[3 + 2 * i]);
    lcd->createChar(cmd[1] - '0', glyph);
    // createChar deja el puntero en la CGRAM: volver a la pantalla
    if (curRow >= 0) placeCursor(); else lcd->setCursor(0, 0);
  } else if (cmd[0] == 'U') {
    if (n >= 4 && (cmd[1] == '0' || cmd[1] == '1')) {
      curRow = cmd[1] - '0';
      curCol = (cmd[2] - '0') * 10 + (cmd[3] - '0');
      if (curCol >= COLS) curCol = COLS - 1;
      lcd->cursor();
      placeCursor();
    } else {
      curRow = -1;
      lcd->noCursor();
    }
  } else if (cmd[0] == 'C') {
    calibrate();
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
  // Barra de progreso: 1 a 4 columnas de pixeles encendidas
  for (uint8_t n = 1; n <= 4; n++) {
    byte bar[8];
    byte line = (byte)(0b11111 << (5 - n)) & 0b11111;
    for (uint8_t i = 0; i < 8; i++) bar[i] = line;
    lcd->createChar(3 + n, bar);
  }

  loadKeypad();
  keypadIdle();

  lcdMsg("\x02 LCD Lyrics", "Esperando PC...");
  Serial.println(F("LCDLYRICS READY"));
}

void loop() {
  readSerial();
  pollKeypad();
  scrollRows();
}
