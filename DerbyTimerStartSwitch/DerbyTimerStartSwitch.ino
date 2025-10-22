/*
  Pinewood Derby Timer (start on release + per-lane events + LED auto-off)

  Pins:
    START_NC  = D8  (C->D8, NC->GND; 10k pull-up D8->5V recommended)
    L1_RX     = D3  (Lane 1 receiver OUT)
    L2_RX     = D7  (Lane 2 receiver OUT)
    LED_L1    = D4
    LED_L2    = D9

  New serial messages for the Pi:
    {"status":"armed","heat":N}
    {"event":"start","heat":N,"t0_raw_us":12345678}
    {"event":"finish","lane":1,"t_raw_us":12347890,"t_us":2200}
    {"heat":N,"t0_raw_us":...,"l1_raw_us":...,"l2_raw_us":...,"lane1_us":...,"lane2_us":...,"winner":X,"dnf":[...]}
*/

#include <Arduino.h>
#include <PinChangeInterrupt.h>

// ------------ Pin map ------------
const uint8_t PIN_START  = 8;   // Start switch input (NC -> GND)
const uint8_t PIN_L1_RX  = 3;   // Lane 1 receiver
const uint8_t PIN_L2_RX  = 7;   // Lane 2 receiver
const uint8_t PIN_LED_L1 = 4;   // Lane 1 LED
const uint8_t PIN_LED_L2 = 9;   // Lane 2 LED

// ------------ Config ------------
const uint8_t EDGE_MODE = FALLING;                 // FALLING if beam -> LOW on break; RISING if -> HIGH on break
const unsigned long DEBOUNCE_US = 2000UL;          // ~2 ms debounce
const unsigned long RESET_AFTER_FIRST_MS = 3000UL; // 3 s
const unsigned long FAILSAFE_MS = 10000UL;         // 10 s
const unsigned long LED_HOLD_MS = 2000UL;          // Keep winner LED on this long after result

// Start-on-release mapping for your current wiring (C->D8, NC->GND):
const int GATE_CLOSED_LEVEL = HIGH; // lever pressed
const int GATE_OPEN_LEVEL   = LOW;  // lever released

// ------------ State ------------
enum RaceState { IDLE, ARMED, RUNNING, REPORTED };

volatile unsigned long t0_raw_us = 0; // start time (absolute micros)
volatile unsigned long t1_raw_us = 0; // lane 1 time (absolute micros)
volatile unsigned long t2_raw_us = 0; // lane 2 time (absolute micros)

volatile bool start_seen = false;
volatile bool l1_seen = false;
volatile bool l2_seen = false;

volatile unsigned long start_last_isr_us = 0;
volatile unsigned long l1_last_isr_us    = 0;
volatile unsigned long l2_last_isr_us    = 0;

RaceState state = IDLE;
unsigned long heat_no = 1;

unsigned long running_since_ms = 0;
unsigned long first_finish_ms  = 0;
bool first_finish_marked = false;

unsigned long reported_at_ms = 0;
bool leds_off_after_hold = false;

// ------------ Helpers ------------
static inline void clrLEDs() {
  digitalWrite(PIN_LED_L1, LOW);
  digitalWrite(PIN_LED_L2, LOW);
  leds_off_after_hold = true;
}

void resetVars() {
  noInterrupts();
  t0_raw_us = 0;
  t1_raw_us = 0;
  t2_raw_us = 0;
  start_seen = false;
  l1_seen = false;
  l2_seen = false;
  start_last_isr_us = 0;
  l1_last_isr_us = 0;
  l2_last_isr_us = 0;
  first_finish_ms = 0;
  first_finish_marked = false;
  interrupts();
  clrLEDs();
}

void printArmed() {
  Serial.print(F("{\"status\":\"armed\",\"heat\":"));
  Serial.print(heat_no);
  Serial.println(F("}"));
}

void printRunningStart() {
  Serial.print(F("{\"event\":\"start\",\"heat\":"));
  Serial.print(heat_no);
  Serial.print(F(",\"t0_raw_us\":"));
  Serial.print(t0_raw_us);
  Serial.println(F("}"));
}

void printLaneFinish(uint8_t lane, unsigned long t_raw) {
  // t_us relative to t0
  unsigned long t_us = (t0_raw_us && t_raw >= t0_raw_us) ? (t_raw - t0_raw_us) : 0UL;
  Serial.print(F("{\"event\":\"finish\",\"lane\":"));
  Serial.print(lane);
  Serial.print(F(",\"t_raw_us\":"));
  Serial.print(t_raw);
  Serial.print(F(",\"t_us\":"));
  Serial.print(t_us);
  Serial.println(F("}"));
}

void emitFinalResult() {
  unsigned long lane1_us = (l1_seen && start_seen) ? (t1_raw_us - t0_raw_us) : 0UL;
  unsigned long lane2_us = (l2_seen && start_seen) ? (t2_raw_us - t0_raw_us) : 0UL;

  uint8_t winner = 0;
  if (l1_seen && l2_seen)      winner = (lane1_us <= lane2_us) ? 1 : 2;
  else if (l1_seen)            winner = 1;
  else if (l2_seen)            winner = 2;

  if (winner == 1) digitalWrite(PIN_LED_L1, HIGH);
  if (winner == 2) digitalWrite(PIN_LED_L2, HIGH);
  leds_off_after_hold = false;

  bool dnf1 = !l1_seen;
  bool dnf2 = !l2_seen;

  Serial.print(F("{\"heat\":"));              Serial.print(heat_no);
  Serial.print(F(",\"t0_raw_us\":"));         Serial.print(t0_raw_us);
  Serial.print(F(",\"l1_raw_us\":"));         Serial.print(l1_seen ? t1_raw_us : 0UL);
  Serial.print(F(",\"l2_raw_us\":"));         Serial.print(l2_seen ? t2_raw_us : 0UL);
  Serial.print(F(",\"lane1_us\":"));          Serial.print(lane1_us);
  Serial.print(F(",\"lane2_us\":"));          Serial.print(lane2_us);
  Serial.print(F(",\"winner\":"));            Serial.print(winner);
  Serial.print(F(",\"dnf\":["));
  bool first = true;
  if (dnf1) { Serial.print(1); first = false; }
  if (dnf2) { if (!first) Serial.print(','); Serial.print(2); }
  Serial.println(F("]}"));

  state = REPORTED;
  reported_at_ms = millis();
}

// ------------ ISRs ------------
void onStartEdge() {
  unsigned long now = micros();
  if (now - start_last_isr_us < DEBOUNCE_US) return;
  start_last_isr_us = now;

  // Start when pin transitions to gate open level (LOW)
  if (digitalRead(PIN_START) == GATE_OPEN_LEVEL) {
    if (!start_seen) {
      start_seen = true;
      t0_raw_us = now;
      running_since_ms = millis();
      state = RUNNING;
      printRunningStart();
    }
  }
}

void onLane1Edge() {
  if (state != RUNNING) return;
  unsigned long now = micros();
  if (now - l1_last_isr_us < DEBOUNCE_US) return;
  l1_last_isr_us = now;
  if (!l1_seen) {
    l1_seen = true;
    t1_raw_us = now;
    printLaneFinish(1, now);
    if (!first_finish_marked) { first_finish_marked = true; first_finish_ms = millis(); }
  }
}

void onLane2Edge() {
  if (state != RUNNING) return;
  unsigned long now = micros();
  if (now - l2_last_isr_us < DEBOUNCE_US) return;
  l2_last_isr_us = now;
  if (!l2_seen) {
    l2_seen = true;
    t2_raw_us = now;
    printLaneFinish(2, now);
    if (!first_finish_marked) { first_finish_marked = true; first_finish_ms = millis(); }
  }
}

// ------------ Setup ------------
void setup() {
  Serial.begin(115200);

  pinMode(PIN_LED_L1, OUTPUT);
  pinMode(PIN_LED_L2, OUTPUT);
  clrLEDs();

  pinMode(PIN_START, INPUT_PULLUP); // NC to GND
  pinMode(PIN_L1_RX, INPUT_PULLUP);
  pinMode(PIN_L2_RX, INPUT_PULLUP);

  attachPCINT(digitalPinToPCINT(PIN_START), onStartEdge, CHANGE);
  if (EDGE_MODE == FALLING) {
    attachPCINT(digitalPinToPCINT(PIN_L1_RX), onLane1Edge, FALLING);
    attachPCINT(digitalPinToPCINT(PIN_L2_RX), onLane2Edge, FALLING);
  } else {
    attachPCINT(digitalPinToPCINT(PIN_L1_RX), onLane1Edge, RISING);
    attachPCINT(digitalPinToPCINT(PIN_L2_RX), onLane2Edge, RISING);
  }

  if (digitalRead(PIN_START) == GATE_CLOSED_LEVEL) {
    state = ARMED;
    printArmed();
  } else {
    state = IDLE;
    Serial.println(F("{\"status\":\"idle\",\"msg\":\"Close gate to arm\"}"));
  }
}

// ------------ Loop ------------
void loop() {
  switch (state) {
    case IDLE:
      if (digitalRead(PIN_START) == GATE_CLOSED_LEVEL) {
        resetVars();
        state = ARMED;
        printArmed();
      }
      break;

    case ARMED:
      // Start happens in ISR when pin goes to GATE_OPEN_LEVEL
      break;

    case RUNNING:
      if (l1_seen && l2_seen) { emitFinalResult(); break; }
      if (first_finish_marked && (millis() - first_finish_ms >= RESET_AFTER_FIRST_MS)) { emitFinalResult(); break; }
      if ((millis() - running_since_ms) >= FAILSAFE_MS && !l1_seen && !l2_seen) { emitFinalResult(); break; }
      break;

    case REPORTED:
      // Auto-off winner LEDs after hold time
      if (!leds_off_after_hold && (millis() - reported_at_ms >= LED_HOLD_MS)) {
        clrLEDs();
      }
      if (digitalRead(PIN_START) == GATE_CLOSED_LEVEL) {
        delay(200);
        heat_no++;
        resetVars();
        state = ARMED;
        printArmed();
      }
      break;
  }
}
