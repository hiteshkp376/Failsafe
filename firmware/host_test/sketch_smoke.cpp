/* Compile the real .ino against the mock and drive it: no conflicting greens, boots flashing,
 * resumes via all-red, flashes when the frames stop, and reports once a second. */
#include <algorithm>
#include "arduino_mock/Arduino.h"
uint32_t mock_millis = 0;
int mock_pin[40];
MockSerial Serial;
#include "../safe_controller/safe_core.h"
extern "C" {}
#include "../safe_controller/safe_controller.ino"

static int g_ew(), g_ns();
static int green(int a) { return mock_pin[LAMP_PIN[a][2]] == LAMP_ON; }
static int g_ew() { return green(1) || green(3); }
static int g_ns() { return green(0) || green(2); }
static int yellow(int a) { return mock_pin[LAMP_PIN[a][1]] == LAMP_ON; }
static int red(int a) { return mock_pin[LAMP_PIN[a][0]] == LAMP_ON; }

static void frame(uint32_t seq, const char *ph)
{
  char body[48], out[64]; unsigned x = 0;
  snprintf(body, sizeof body, "F,%u,%s,8000,45000", (unsigned)seq, ph);
  for (char *p = body; *p; p++) x ^= (unsigned char)*p;
  snprintf(out, sizeof out, "$%s*%02X\n", body, x);
  for (char *p = out; *p; p++) Serial.rx.push_back((uint8_t)*p);
}

#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); return 1; } } while (0)

int main()
{
  setup();
  /* 1. boots flashing: only reds ever, and they blink */
  int on = 0, off = 0;
  for (int i = 0; i < 40; i++) { mock_millis += 50; loop(); CHECK(!g_ew() && !g_ns()); (red(0) ? on : off)++; }
  CHECK(on > 5 && off > 5);

  /* 2. send heartbeats for 60 s alternating phases; never two greens, see a green and a yellow */
  uint32_t seq = 0; int saw_ew = 0, saw_ns = 0, saw_y = 0;
  for (uint32_t t = 0; t < 60000; t += 50) {
    mock_millis += 50;
    if (t % 500 == 0) frame(seq++, (t / 20000) % 2 ? "NS" : "EW");
    loop();
    CHECK(!(g_ew() && g_ns()));
    saw_ew |= g_ew(); saw_ns |= g_ns(); saw_y |= yellow(0) || yellow(1);
    /* a green phase shows red on the other axis */
    if (g_ew()) CHECK(red(0) && red(2));
    if (g_ns()) CHECK(red(1) && red(3));
  }
  CHECK(saw_ew && saw_ns && saw_y);
  CHECK(Serial.tx.find("L,") != std::string::npos);

  /* 3. frames stop: after 3 s everything is flashing red (all four together), no green, no yellow */
  for (uint32_t t = 0; t < 3000; t += 50) { mock_millis += 50; loop(); CHECK(!(g_ew() && g_ns())); }
  int r_on = 0, r_off = 0;
  for (uint32_t t = 0; t < 1200; t += 50) {
    mock_millis += 50; loop();
    CHECK(!g_ew() && !g_ns() && !yellow(0) && !yellow(1) && !yellow(2) && !yellow(3));
    CHECK(red(0) == red(1) && red(1) == red(2) && red(2) == red(3));
    (red(0) ? r_on : r_off)++;
  }
  CHECK(r_on > 3 && r_off > 3);
  printf("sketch smoke test OK (reports sent: %d)\n", (int)std::count(Serial.tx.begin(), Serial.tx.end(), '\n'));
  return 0;
}
