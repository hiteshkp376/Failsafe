# Safe controller firmware (the part that touches the lamps)

Same rules as `failsafe/safe_controller.py`, written as portable C so it runs on an
Arduino Uno / Nano / Mega, an STM32 Nucleo (via the STM32duino core), or any chip with a C compiler.

```
firmware/
  safe_controller/
    safe_controller.ino   Arduino sketch: pins, serial, watchdog, lamp outputs, 1 s report line
    safe_core.c / .h      the rules (no hardware calls, no malloc, millis() wrap-safe)
  host_test/
    sc_cli.c              test driver: stdin commands in, state out
    sketch_smoke.cpp      runs the real .ino against a MOCK of the Arduino API
    arduino_mock/Arduino.h
tests/test_firmware_parity.py   C vs Python on random inputs, 82 tests in the repo in total
```

## What has and has not been checked

- CHECKED (here, on a PC): the C core gives **identical state, phase, sequence number, lamps and flash count** to the Python
  reference on 6 x 6000 random steps (good frames, stale sequence numbers, corrupted bytes, truncated frames, garbage, long
  silences). I broke the C code three different ways and the test failed each time. The core never shows two greens, and is correct across the 32-bit
  millisecond wrap. The `.ino` compiles against a mock Arduino API and passes a smoke test.
- NOT CHECKED: any real board. Pin numbers, the watchdog, serial speed, flash/RAM use, and electrical wiring are untested.
  The bring-up steps are at the top of `safe_controller.ino`. Do them in order, with LEDs only.

## Put it on a board

1. Arduino IDE: open `firmware/safe_controller/safe_controller.ino` (keep the three files together), pick your board, upload.
2. Wire 12 LEDs (each: pin, 330 ohm, LED, GND) following the `LAMP_PIN` table. Relay modules that switch on LOW: set `LAMP_ON` to `LOW`.
3. Uno/Nano: the serial port is shared with USB, so the sketch prints nothing except the report line.
4. Run the demo with the board mirrored: `python run_demo.py --serial COM5` (or `/dev/ttyACM0`). The dashboard compares the board's
   report line with the Python shadow.
5. STM32 Nucleo through STM32duino: pin names in the table (`A0`, 2..12) may need changing, and check which serial port is the
   ST-LINK virtual COM port on your board (not verified here). The sketch uses `IWatchdog` (independent watchdog) on STM32 and `avr/wdt` on AVR;
   on any other core there is no watchdog and it must not be used for anything real.

## Rules worth knowing before you change anything

- A reset is safe by design: the board always boots into FLASH and needs 3 good frames and 2 s of all-red before any green.
- The only way a lamp changes is through `sc_tick`. Do not add `digitalWrite` calls anywhere else.
- Frame numbers are 1 to 9 digits; the Python decoder was made equally strict so both sides accept the same frames.
- Real controllers also use a separate hardware conflict monitor; this design has none (software only). Say so if a judge asks.
