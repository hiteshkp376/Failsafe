/* Minimal mock of the Arduino API so the sketch can be compiled and smoke-tested on a PC.
 * It checks syntax and logic, NOT that your board's pins/timers behave. */
#ifndef ARDUINO_MOCK_H
#define ARDUINO_MOCK_H
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <deque>
#include <string>

#define HIGH 1
#define LOW 0
#define OUTPUT 1
#define A0 14
typedef bool boolean;

extern uint32_t mock_millis;
extern int mock_pin[40];
inline uint32_t millis() { return mock_millis; }
inline void pinMode(uint8_t, uint8_t) {}
inline void digitalWrite(uint8_t p, uint8_t v) { mock_pin[p] = v; }
inline void wdt_reset_mock() {}

struct MockSerial {
  std::deque<uint8_t> rx;
  std::string tx;
  void begin(unsigned long) {}
  int available() { return (int)rx.size(); }
  int read() { if (rx.empty()) return -1; int b = rx.front(); rx.pop_front(); return b; }
  void print(const char *s) { tx += s; }
};
extern MockSerial Serial;
#endif
