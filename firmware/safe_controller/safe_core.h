/* safe_core: the SAFE CONTROLLER logic, portable C (no hardware, no malloc).
 *
 * Port of failsafe/safe_controller.py. The Python file and its tests are the
 * specification; tests/test_firmware_parity.py runs this code and the Python
 * code on the same random inputs and requires identical lamp output.
 *
 * Rules it enforces no matter what the processor asks:
 *   - never two conflicting greens (lamps are derived from ONE phase)
 *   - green is never shorter than min green
 *   - every change goes GREEN -> YELLOW -> ALL-RED -> GREEN
 *   - hard maximum green (no starvation)
 *   - no valid frame for 2 s -> FLASH; leaving FLASH needs 3 good frames,
 *     then ALL-RED, then green
 *   - bad checksum / bad phase / old sequence number -> frame ignored
 *
 * Frame:  $F,<seq>,<EW|NS>,<min_green_ms>,<max_green_ms>*<XOR of body, 2 hex>\n
 * Numbers are 1..9 decimal digits (stricter than Python, which accepts more).
 * Time is a free-running uint32 millisecond counter; wrap-around (49 days) is safe.
 */
#ifndef SAFE_CORE_H
#define SAFE_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum { SC_FLASH = 0, SC_GREEN = 1, SC_YELLOW = 2, SC_ALLRED = 3 } sc_state_t;
typedef enum { SC_EW = 0, SC_NS = 1 } sc_phase_t;

typedef struct {
    uint32_t min_green_ms;          /* 8000  */
    uint32_t yellow_ms;             /* 3000  */
    uint32_t all_red_ms;            /* 2000  */
    uint32_t hard_max_green_ms;     /* 90000 */
    uint32_t heartbeat_timeout_ms;  /* 2000  */
    uint8_t  resume_heartbeats;     /* 3     */
} sc_config_t;

#define SC_LINE_MAX 64

typedef struct {
    sc_config_t cfg;
    sc_state_t state;
    sc_phase_t phase, next_phase, req_phase;
    uint32_t since_ms;
    uint8_t  have_hb;
    uint32_t last_hb_ms;
    int32_t  last_seq;              /* -1 until the first frame */
    uint8_t  good_hb;
    uint32_t req_min_ms, req_max_ms;
    uint32_t flash_count;           /* times we fell into FLASH after running */
    uint32_t reject_count;          /* frames rejected for any reason */
    char     line[SC_LINE_MAX];
    uint8_t  line_len;
    uint8_t  line_overflow;
} sc_t;

void sc_config_default(sc_config_t *cfg);
/* Power-up state is always FLASH. */
void sc_init(sc_t *sc, const sc_config_t *cfg, uint32_t now_ms);

/* Feed one received byte. Returns 1 when a complete, valid, in-sequence frame
 * was just accepted, 0 otherwise (partial line, or rejected line). */
int  sc_feed_byte(sc_t *sc, uint32_t now_ms, uint8_t byte);

/* Call often (every loop, at least every ~100 ms). */
void sc_tick(sc_t *sc, uint32_t now_ms);

/* Lamp for approach 0..3 = N,E,S,W: 'R','Y','G', or 'F' (flashing red). */
char sc_lamp(const sc_t *sc, int approach);
/* "L,<seq>,<STATE>,<PHASE>,<NESW>\n" (same text as the Python report()). */
int  sc_report(const sc_t *sc, char *buf, size_t n);

const char *sc_state_name(sc_state_t s);
const char *sc_phase_name(sc_phase_t p);

#ifdef __cplusplus
}
#endif
#endif
