/* FailSafe Signal: SAFE CONTROLLER sketch (Arduino Uno / Nano / Mega, or STM32 via STM32duino).
 *
 * The ONLY thing that touches the lamps. The laptop/edge box can only ASK for a
 * phase over serial; the rules live in safe_core.c (tested against the Python
 * reference, see tests/test_firmware_parity.py).
 *
 *   Serial in : $F,<seq>,<EW|NS>,<min_green_ms>,<max_green_ms>*<XOR hex>\n
 *   Serial out: L,<seq>,<STATE>,<PHASE>,<N E S W lamps>\n   (once a second)
 *
 * NOT RUN ON A REAL BOARD YET. Checked: compiles against a mock of the Arduino API
 * and passes a host smoke test. First thing to do on hardware: see "BRING-UP" below.
 *
 * WIRING (change the pin table to suit). Each lamp: pin -> 330 ohm -> LED -> GND.
 * With a relay board or SSR module, set LAMP_ON to LOW if it is active-low.
 * Uno/Nano: Serial is shared with the USB cable, so DO NOT Serial.print anything
 * except the report line (the laptop reads it).
 *
 * BRING-UP (do these in order, with LEDs only, no mains):
 *  1. Power up: all four reds must FLASH together at 1 Hz.
 *  2. Send 3 frames, 0.5 s apart (python run_demo.py --serial <port>, or a serial
 *     terminal). Expect: 2 s all-red, then green on the asked phase.
 *  3. Unplug the USB cable (or stop sending). Within 2 s all reds must flash.
 *  4. Test the watchdog: temporarily add  while(1){}  in loop(); the board must
 *     reset (reds flash again) in about a second.
 */
#include "safe_core.h"

#if defined(ARDUINO_ARCH_AVR)
  #include <avr/wdt.h>
  #define WDT_START()  wdt_enable(WDTO_1S)
  #define WDT_PET()    wdt_reset()
#elif defined(ARDUINO_ARCH_STM32)
  #include <IWatchdog.h>
  #define WDT_START()  IWatchdog.begin(1000000UL)   /* 1 s, independent clock */
  #define WDT_PET()    IWatchdog.reload()
#else
  #define WDT_START()  /* no watchdog on this core: do NOT use for anything real */
  #define WDT_PET()
#endif

#define LAMP_ON  HIGH
#define LAMP_OFF LOW
#define BAUD     115200

/* [approach N,E,S,W][R,Y,G] */
static const uint8_t LAMP_PIN[4][3] = {
  { 2,  3,  4},   /* N */
  { 5,  6,  7},   /* E */
  { 8,  9, 10},   /* S */
  {11, 12, A0},   /* W */
};

static sc_t sc;
static uint32_t last_report_ms;

static void write_lamps(uint32_t now)
{
  const bool blink_on = ((now / 500u) & 1u) == 0u;          /* 1 Hz flash */
  for (uint8_t a = 0; a < 4; a++) {
    const char c = sc_lamp(&sc, a);
    const bool r = (c == 'R') || (c == 'F' && blink_on);
    const bool y = (c == 'Y');
    const bool g = (c == 'G');
    digitalWrite(LAMP_PIN[a][0], r ? LAMP_ON : LAMP_OFF);
    digitalWrite(LAMP_PIN[a][1], y ? LAMP_ON : LAMP_OFF);
    digitalWrite(LAMP_PIN[a][2], g ? LAMP_ON : LAMP_OFF);
  }
}

void setup()
{
  for (uint8_t a = 0; a < 4; a++)
    for (uint8_t c = 0; c < 3; c++) {
      pinMode(LAMP_PIN[a][c], OUTPUT);
      digitalWrite(LAMP_PIN[a][c], LAMP_OFF);
    }
  Serial.begin(BAUD);
  sc_init(&sc, NULL, millis());                 /* boots in FLASH, always */
  last_report_ms = millis();
  WDT_START();
}

void loop()
{
  const uint32_t now = millis();

  while (Serial.available() > 0)
    sc_feed_byte(&sc, now, (uint8_t)Serial.read());

  sc_tick(&sc, now);
  write_lamps(now);

  if (now - last_report_ms >= 1000u) {
    char buf[40];
    last_report_ms = now;
    if (sc_report(&sc, buf, sizeof buf) > 0) Serial.print(buf);
  }
  WDT_PET();
}
