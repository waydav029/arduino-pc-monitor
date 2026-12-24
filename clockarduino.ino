#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// WAYDAV Smart Arduino LCD Control Center Firmware v1.0
// Hardware: Arduino Uno + 16x2 I2C LCD at 0x27, Serial 9600 baud
//
// Features:
// - Both rows (0 and 1) are completely independent.
// - Either row (or both, or neither) can display:
//     * Local digital clock (12h/24h, optional seconds, optional AM/PM, L/C/R align)
//     * Static custom/dynamic text (up to 16 chars)
//     * Independently scrolling text (up to 128 chars, configurable speed & gap)
//     * Blank / disabled
// - Zero blocking delays (fully millis()-driven).
// - Diff-based LCD rendering: never calls lcd.clear(), writes only changed characters.
// - Framed serial protocol with XOR checksum verification: <CMD>|<ARGS>*<XX>\n
// - Backward-compatible with legacy plain "HH:MM:SS\n" clock sync.
// - Clock keeps running locally even if PC disconnects or closes.

LiquidCrystal_I2C lcd(0x27, 16, 2);

const byte LCD_COLS = 16;
const byte LCD_ROWS = 2;
const byte MAX_TEXT_LEN = 128;
const byte RX_BUF_SIZE = 168;

// Row modes
const byte MODE_OFF    = 0;
const byte MODE_STATIC = 1;
const byte MODE_SCROLL = 2;
const byte MODE_CLOCK  = 3;

// Alignment
const byte ALIGN_LEFT   = 0;
const byte ALIGN_CENTER = 1;
const byte ALIGN_RIGHT  = 2;

// Local clock state (advances independently via millis)
byte clockHours = 0;
byte clockMinutes = 0;
byte clockSeconds = 0;
bool clockSynced = false;
unsigned long lastTickMillis = 0;

struct RowState {
  byte mode;
  // Text / scroll buffer
  char text[MAX_TEXT_LEN + 1];
  byte textLen;
  // Scroll settings
  unsigned int scrollIntervalMs;
  byte scrollGap;
  unsigned int scrollPos;
  unsigned long lastScrollMillis;
  // Clock format settings
  bool is24Hour;
  bool showSeconds;
  bool showAmPm;
  byte align;
  // Render state
  bool dirty;
};

RowState rows[LCD_ROWS];
char rowShown[LCD_ROWS][LCD_COLS + 1];

// Serial receive buffer
char rxBuf[RX_BUF_SIZE];
byte rxLen = 0;
bool rxOverflow = false;

char sanitizeChar(char c) {
  if (c >= 32 && c <= 126) return c;
  return ' ';
}

byte hexNibble(char c) {
  if (c >= '0' && c <= '9') return (byte)(c - '0');
  if (c >= 'A' && c <= 'F') return (byte)(c - 'A' + 10);
  if (c >= 'a' && c <= 'f') return (byte)(c - 'a' + 10);
  return 0xFF;
}

byte computeXor(const char* s, int len) {
  byte cs = 0;
  for (int i = 0; i < len; i++) {
    cs ^= (byte)s[i];
  }
  return cs;
}

void sendFramed(const char* payload) {
  byte cs = computeXor(payload, strlen(payload));
  Serial.print(payload);
  Serial.print('*');
  if (cs < 16) Serial.print('0');
  Serial.println(cs, HEX);
}

void sendAck(const char* tag) {
  char buf[32];
  snprintf(buf, sizeof(buf), "ACK|%s", tag);
  sendFramed(buf);
}

void sendErr(const char* code) {
  char buf[32];
  snprintf(buf, sizeof(buf), "ERR|%s", code);
  sendFramed(buf);
}

void sendPong() {
  char buf[48];
  snprintf(buf, sizeof(buf), "PONG|1.0|%u|%u|%02u:%02u:%02u|%u",
           rows[0].mode, rows[1].mode,
           clockHours, clockMinutes, clockSeconds,
           clockSynced ? 1 : 0);
  sendFramed(buf);
}

// Write only contiguous spans of characters that differ from rowShown[row].
// Never touches the other row and never calls lcd.clear().
void commitRow(byte row, const char* target) {
  byte col = 0;
  while (col < LCD_COLS) {
    if (target[col] != rowShown[row][col]) {
      lcd.setCursor(col, row);
      while (col < LCD_COLS && target[col] != rowShown[row][col]) {
        lcd.write((uint8_t)target[col]);
        rowShown[row][col] = target[col];
        col++;
      }
    } else {
      col++;
    }
  }
}

void fillAligned(char* out, const char* src, byte srcLen, byte align) {
  for (byte i = 0; i < LCD_COLS; i++) out[i] = ' ';
  out[LCD_COLS] = '\0';

  if (srcLen > LCD_COLS) srcLen = LCD_COLS;
  byte offset = 0;
  if (align == ALIGN_CENTER && srcLen < LCD_COLS) {
    offset = (LCD_COLS - srcLen) / 2;
  } else if (align == ALIGN_RIGHT && srcLen < LCD_COLS) {
    offset = LCD_COLS - srcLen;
  }
  for (byte i = 0; i < srcLen; i++) {
    out[offset + i] = sanitizeChar(src[i]);
  }
}

void renderRow(byte row) {
  RowState& r = rows[row];
  char target[LCD_COLS + 1];

  if (r.mode == MODE_OFF) {
    for (byte i = 0; i < LCD_COLS; i++) target[i] = ' ';
    target[LCD_COLS] = '\0';
  }
  else if (r.mode == MODE_STATIC) {
    fillAligned(target, r.text, r.textLen, r.align);
  }
  else if (r.mode == MODE_SCROLL) {
    if (r.textLen <= LCD_COLS) {
      fillAligned(target, r.text, r.textLen, r.align);
    } else {
      unsigned int cycle = (unsigned int)r.textLen + (unsigned int)r.scrollGap;
      for (byte i = 0; i < LCD_COLS; i++) {
        unsigned int idx = (r.scrollPos + i) % cycle;
        target[i] = (idx < r.textLen) ? sanitizeChar(r.text[idx]) : ' ';
      }
      target[LCD_COLS] = '\0';
    }
  }
  else if (r.mode == MODE_CLOCK) {
    char tbuf[LCD_COLS + 1];
    byte displayHour = clockHours;
    const char* period = "";

    if (!r.is24Hour) {
      displayHour = clockHours % 12;
      if (displayHour == 0) displayHour = 12;
      period = (clockHours >= 12) ? "PM" : "AM";
    }

    if (r.showSeconds) {
      if (!r.is24Hour && r.showAmPm) {
        snprintf(tbuf, sizeof(tbuf), "%02u:%02u:%02u %s", displayHour, clockMinutes, clockSeconds, period);
      } else {
        snprintf(tbuf, sizeof(tbuf), "%02u:%02u:%02u", displayHour, clockMinutes, clockSeconds);
      }
    } else {
      if (!r.is24Hour && r.showAmPm) {
        snprintf(tbuf, sizeof(tbuf), "%02u:%02u %s", displayHour, clockMinutes, period);
      } else {
        snprintf(tbuf, sizeof(tbuf), "%02u:%02u", displayHour, clockMinutes);
      }
    }

    fillAligned(target, tbuf, (byte)strlen(tbuf), r.align);
  } else {
    for (byte i = 0; i < LCD_COLS; i++) target[i] = ' ';
    target[LCD_COLS] = '\0';
  }

  commitRow(row, target);
  r.dirty = false;
}

void setRowText(byte row, const char* src, bool scroll, unsigned int speedMs, byte gap, byte align) {
  RowState& r = rows[row];
  byte len = 0;
  while (src[len] != '\0' && len < MAX_TEXT_LEN) {
    r.text[len] = sanitizeChar(src[len]);
    len++;
  }
  r.text[len] = '\0';
  r.textLen = len;
  r.align = (align <= ALIGN_RIGHT) ? align : ALIGN_LEFT;

  if (scroll && len > LCD_COLS) {
    if (speedMs < 100) speedMs = 100;
    if (speedMs > 5000) speedMs = 5000;
    if (gap < 1) gap = 1;
    if (gap > 10) gap = 10;
    // Keep scroll position when updating same mode with different speed?
    // Reset to 0 when text content changes so new messages start cleanly.
    r.mode = MODE_SCROLL;
    r.scrollIntervalMs = speedMs;
    r.scrollGap = gap;
    r.scrollPos = 0;
    r.lastScrollMillis = millis();
  } else {
    r.mode = MODE_STATIC;
    r.scrollPos = 0;
  }
  r.dirty = true;
}

bool parseRowIndex(const char* s, byte& rowOut) {
  if (s[0] == '0' && s[1] == '\0') { rowOut = 0; return true; }
  if (s[0] == '1' && s[1] == '\0') { rowOut = 1; return true; }
  return false;
}

// Extract next '|' delimited token; advances pointer past '|'.
bool nextToken(char*& p, char*& tokOut) {
  if (p == NULL || *p == '\0') return false;
  tokOut = p;
  char* sep = strchr(p, '|');
  if (sep != NULL) {
    *sep = '\0';
    p = sep + 1;
  } else {
    p = p + strlen(p);
  }
  return true;
}

void markClockRowsDirty() {
  for (byte r = 0; r < LCD_ROWS; r++) {
    if (rows[r].mode == MODE_CLOCK) {
      rows[r].dirty = true;
    }
  }
}

void handleCommand(char* msg) {
  if (msg[0] == '\0') return;

  // Check for trailing *XX XOR checksum
  int len = (int)strlen(msg);
  if (len >= 3 && msg[len - 3] == '*') {
    byte hi = hexNibble(msg[len - 2]);
    byte lo = hexNibble(msg[len - 1]);
    if (hi != 0xFF && lo != 0xFF) {
      byte expected = (byte)((hi << 4) | lo);
      byte actual = computeXor(msg, len - 3);
      if (actual != expected) {
        sendErr("CSUM");
        return;
      }
      msg[len - 3] = '\0';
      len -= 3;
    }
  }

  // Backward compatibility: legacy "HH:MM:SS" clock sync
  int lh, lm, ls;
  if (len >= 7 && len <= 8 && strchr(msg, '|') == NULL &&
      sscanf(msg, "%d:%d:%d", &lh, &lm, &ls) == 3) {
    if (lh >= 0 && lh < 24 && lm >= 0 && lm < 60 && ls >= 0 && ls < 60) {
      clockHours = (byte)lh;
      clockMinutes = (byte)lm;
      clockSeconds = (byte)ls;
      clockSynced = true;
      lastTickMillis = millis();
      markClockRowsDirty();
      sendAck("SYNC");
      return;
    }
  }

  char* p = msg;
  char* cmd = NULL;
  if (!nextToken(p, cmd)) return;

  if (strcmp(cmd, "PING") == 0) {
    sendPong();
    return;
  }

  if (strcmp(cmd, "SYNC") == 0) {
    char *sh, *sm, *ss;
    if (!nextToken(p, sh) || !nextToken(p, sm) || !nextToken(p, ss)) {
      sendErr("ARGS");
      return;
    }
    int h = atoi(sh);
    int m = atoi(sm);
    int s = atoi(ss);
    if (h < 0 || h >= 24 || m < 0 || m >= 60 || s < 0 || s >= 60) {
      sendErr("TIME");
      return;
    }
    clockHours = (byte)h;
    clockMinutes = (byte)m;
    clockSeconds = (byte)s;
    clockSynced = true;
    lastTickMillis = millis();
    markClockRowsDirty();
    sendAck("SYNC");
    return;
  }

  if (strcmp(cmd, "TXT") == 0) {
    // TXT|<row>|<align>|<text>  (or legacy TXT|<row>|<text>)
    char* srow;
    if (!nextToken(p, srow)) { sendErr("ARGS"); return; }
    byte row;
    if (!parseRowIndex(srow, row)) { sendErr("ROW"); return; }

    byte align = ALIGN_LEFT;
    const char* text = p;
    // Detect optional single-digit align token followed by '|'
    if ((p[0] == '0' || p[0] == '1' || p[0] == '2') && p[1] == '|') {
      align = (byte)(p[0] - '0');
      text = p + 2;
    }
    setRowText(row, text, false, 400, 3, align);
    sendAck(row == 0 ? "TXT0" : "TXT1");
    return;
  }

  if (strcmp(cmd, "SCR") == 0) {
    // SCR|<row>|<speedMs>|<gap>|<text>
    char *srow, *sspeed, *sgap;
    if (!nextToken(p, srow) || !nextToken(p, sspeed) || !nextToken(p, sgap)) {
      sendErr("ARGS");
      return;
    }
    byte row;
    if (!parseRowIndex(srow, row)) { sendErr("ROW"); return; }
    unsigned int speedMs = (unsigned int)atol(sspeed);
    byte gap = (byte)atoi(sgap);
    setRowText(row, p, true, speedMs, gap, ALIGN_LEFT);
    sendAck(row == 0 ? "SCR0" : "SCR1");
    return;
  }

  if (strcmp(cmd, "CLK") == 0) {
    // CLK|<row>|<is24>|<showSec>|<showAmPm>|<align>
    char *srow, *sis24, *ssec, *sampm, *salign;
    if (!nextToken(p, srow) || !nextToken(p, sis24) || !nextToken(p, ssec) || !nextToken(p, sampm)) {
      sendErr("ARGS");
      return;
    }
    byte row;
    if (!parseRowIndex(srow, row)) { sendErr("ROW"); return; }
    byte align = ALIGN_LEFT;
    if (nextToken(p, salign)) {
      int a = atoi(salign);
      if (a >= 0 && a <= 2) align = (byte)a;
    }
    RowState& r = rows[row];
    r.mode = MODE_CLOCK;
    r.is24Hour = (atoi(sis24) != 0);
    r.showSeconds = (atoi(ssec) != 0);
    r.showAmPm = (atoi(sampm) != 0);
    r.align = align;
    r.dirty = true;
    sendAck(row == 0 ? "CLK0" : "CLK1");
    return;
  }

  if (strcmp(cmd, "OFF") == 0) {
    char* srow;
    if (!nextToken(p, srow)) { sendErr("ARGS"); return; }
    byte row;
    if (!parseRowIndex(srow, row)) { sendErr("ROW"); return; }
    rows[row].mode = MODE_OFF;
    rows[row].dirty = true;
    sendAck(row == 0 ? "OFF0" : "OFF1");
    return;
  }

  if (strcmp(cmd, "BL") == 0) {
    char* sstate;
    if (!nextToken(p, sstate)) { sendErr("ARGS"); return; }
    if (atoi(sstate) != 0) lcd.backlight();
    else lcd.noBacklight();
    sendAck("BL");
    return;
  }

  sendErr("CMD");
}

void setup() {
  Serial.begin(9600);

  lcd.init();
  lcd.backlight();

  for (byte r = 0; r < LCD_ROWS; r++) {
    for (byte c = 0; c < LCD_COLS; c++) {
      rowShown[r][c] = '\0'; // Force first render of every cell
    }
    rowShown[r][LCD_COLS] = '\0';
    rows[r].mode = MODE_OFF;
    rows[r].text[0] = '\0';
    rows[r].textLen = 0;
    rows[r].scrollIntervalMs = 350;
    rows[r].scrollGap = 3;
    rows[r].scrollPos = 0;
    rows[r].lastScrollMillis = millis();
    rows[r].is24Hour = false;
    rows[r].showSeconds = true;
    rows[r].showAmPm = true;
    rows[r].align = ALIGN_LEFT;
    rows[r].dirty = true;
  }

  // Preserve original boot behavior until PC sends row assignments
  setRowText(0, "WAYDAV'S PC -_-", false, 350, 3, ALIGN_LEFT);
  rows[1].mode = MODE_CLOCK;
  rows[1].is24Hour = false;
  rows[1].showSeconds = true;
  rows[1].showAmPm = true;
  rows[1].align = ALIGN_LEFT;
  rows[1].dirty = true;

  lastTickMillis = millis();

  renderRow(0);
  renderRow(1);
  sendFramed("READY|WAYDAV|1.0");
}

void loop() {
  // 1. Non-blocking serial reception
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      if (!rxOverflow) {
        rxBuf[rxLen] = '\0';
        handleCommand(rxBuf);
      } else {
        sendErr("OVF");
      }
      rxLen = 0;
      rxOverflow = false;
    } else if (c != '\r') {
      if (rxLen < RX_BUF_SIZE - 1) {
        rxBuf[rxLen++] = c;
      } else {
        rxOverflow = true;
      }
    }
  }

  unsigned long now = millis();

  // 2. Local clock tick (independent of PC communication)
  if (now - lastTickMillis >= 1000) {
    // Advance by elapsed whole seconds without drift
    while (now - lastTickMillis >= 1000) {
      lastTickMillis += 1000;
      clockSeconds++;
      if (clockSeconds >= 60) {
        clockSeconds = 0;
        clockMinutes++;
        if (clockMinutes >= 60) {
          clockMinutes = 0;
          clockHours++;
          if (clockHours >= 24) {
            clockHours = 0;
          }
        }
      }
    }
    markClockRowsDirty();
  }

  // 3. Independent per-row scrolling timers
  for (byte r = 0; r < LCD_ROWS; r++) {
    RowState& row = rows[r];
    if (row.mode == MODE_SCROLL && row.textLen > LCD_COLS) {
      if (now - row.lastScrollMillis >= row.scrollIntervalMs) {
        row.lastScrollMillis = now;
        unsigned int cycle = (unsigned int)row.textLen + (unsigned int)row.scrollGap;
        row.scrollPos = (row.scrollPos + 1) % cycle;
        row.dirty = true;
      }
    }
  }

  // 4. Diff-based render of only dirty rows
  for (byte r = 0; r < LCD_ROWS; r++) {
    if (rows[r].dirty) {
      renderRow(r);
    }
  }
}
