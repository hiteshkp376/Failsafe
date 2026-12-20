#include "safe_core.h"

#include <stdio.h>
#include <string.h>

void sc_config_default(sc_config_t *c)
{
    c->min_green_ms = 8000u;
    c->yellow_ms = 3000u;
    c->all_red_ms = 2000u;
    c->hard_max_green_ms = 90000u;
    c->heartbeat_timeout_ms = 2000u;
    c->resume_heartbeats = 3u;
}

static void enter(sc_t *sc, sc_state_t s, uint32_t now)
{
    sc->state = s;
    sc->since_ms = now;
    if (s == SC_FLASH) sc->good_hb = 0u;
}

void sc_init(sc_t *sc, const sc_config_t *cfg, uint32_t now_ms)
{
    memset(sc, 0, sizeof *sc);
    if (cfg) sc->cfg = *cfg; else sc_config_default(&sc->cfg);
    sc->state = SC_FLASH;
    sc->since_ms = now_ms;
    sc->phase = sc->next_phase = sc->req_phase = SC_EW;
    sc->last_seq = -1;
    sc->req_min_ms = sc->cfg.min_green_ms;
    sc->req_max_ms = sc->cfg.hard_max_green_ms;
}

/* ------------------------------------------------------------ frame parser */
static int is_ws(char c) { return c == ' ' || c == '\t' || c == '\r' || c == '\v' || c == '\f'; }

static int hexval(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

/* 1..9 decimal digits, nothing else. */
static int parse_u(const char *s, size_t n, uint32_t *out)
{
    uint32_t v = 0;
    size_t i;
    if (n < 1 || n > 9) return 0;
    for (i = 0; i < n; i++) {
        if (s[i] < '0' || s[i] > '9') return 0;
        v = v * 10u + (uint32_t)(s[i] - '0');
    }
    *out = v;
    return 1;
}

static int parse_frame(char *s, size_t n, int32_t *seq, sc_phase_t *ph, uint32_t *mn, uint32_t *mx)
{
    size_t star, i, f[6], nf = 0, b0;
    unsigned x = 0;
    uint32_t seq_u;
    int h1, h2;

    while (n && is_ws(s[n - 1])) n--;
    while (n && is_ws(*s)) { s++; n--; }
    if (n < 4 || s[0] != '$') return 0;

    /* last '*' */
    star = n;
    for (i = n; i > 0; i--) if (s[i - 1] == '*') { star = i - 1; break; }
    if (star == n || n - star != 3) return 0;            /* exactly 2 hex chars after '*' */
    h1 = hexval(s[star + 1]); h2 = hexval(s[star + 2]);
    if (h1 < 0 || h2 < 0) return 0;
    b0 = 1;                                               /* body = s[1..star) */
    for (i = b0; i < star; i++) x ^= (unsigned char)s[i];
    if ((unsigned)((h1 << 4) | h2) != x) return 0;

    /* split body on ',' into exactly 5 fields: F,seq,phase,min,max */
    f[0] = b0;
    for (i = b0; i < star; i++) {
        if (s[i] == ',') { if (++nf > 4) return 0; f[nf] = i + 1; }
    }
    if (nf != 4) return 0;
    f[5] = star + 1;                                      /* sentinel: end of field 4 is star */
    if (!(f[1] - f[0] == 2 && s[f[0]] == 'F')) return 0;
    if (!parse_u(s + f[1], f[2] - 1 - f[1], &seq_u)) return 0;
    if (f[3] - 1 - f[2] != 2) return 0;
    if (s[f[2]] == 'E' && s[f[2] + 1] == 'W') *ph = SC_EW;
    else if (s[f[2]] == 'N' && s[f[2] + 1] == 'S') *ph = SC_NS;
    else return 0;
    if (!parse_u(s + f[3], f[4] - 1 - f[3], mn)) return 0;
    if (!parse_u(s + f[4], star - f[4], mx)) return 0;
    *seq = (int32_t)seq_u;
    return 1;
}

static int accept(sc_t *sc, uint32_t now, int32_t seq, sc_phase_t ph, uint32_t mn, uint32_t mx)
{
    if (seq <= sc->last_seq) { sc->reject_count++; return 0; }   /* old / replayed */
    sc->last_seq = seq;
    sc->have_hb = 1u;
    sc->last_hb_ms = now;
    sc->req_phase = ph;
    sc->req_min_ms = mn;
    sc->req_max_ms = mx;
    if (sc->state == SC_FLASH && sc->good_hb < 255u) sc->good_hb++;
    return 1;
}

int sc_feed_byte(sc_t *sc, uint32_t now_ms, uint8_t byte)
{
    int32_t seq; sc_phase_t ph; uint32_t mn, mx;
    int ok = 0;

    if (byte != '\n') {
        if (sc->line_len < SC_LINE_MAX) sc->line[sc->line_len++] = (char)byte;
        else sc->line_overflow = 1u;
        return 0;
    }
    if (sc->line_overflow || !parse_frame(sc->line, sc->line_len, &seq, &ph, &mn, &mx)) {
        sc->reject_count++;
    } else {
        ok = accept(sc, now_ms, seq, ph, mn, mx);
    }
    sc->line_len = 0u;
    sc->line_overflow = 0u;
    return ok;
}

/* ------------------------------------------------------------------- clock */
static sc_phase_t other(sc_phase_t p) { return p == SC_EW ? SC_NS : SC_EW; }

void sc_tick(sc_t *sc, uint32_t now)
{
    uint32_t elapsed = now - sc->since_ms;                /* wrap-safe */
    uint32_t hb_age = now - sc->last_hb_ms;

    if (sc->state != SC_FLASH) {
        if (!sc->have_hb || hb_age > sc->cfg.heartbeat_timeout_ms) {
            enter(sc, SC_FLASH, now);
            sc->flash_count++;
            return;
        }
    }

    switch (sc->state) {
    case SC_FLASH: {
        int fresh = sc->have_hb && hb_age <= sc->cfg.heartbeat_timeout_ms;
        if (!fresh) sc->good_hb = 0u;
        if (sc->good_hb >= sc->cfg.resume_heartbeats && fresh) {
            sc->phase = sc->next_phase = sc->req_phase;
            enter(sc, SC_ALLRED, now);
        }
        break;
    }
    case SC_GREEN: {
        uint32_t rmin = sc->req_min_ms < sc->cfg.hard_max_green_ms ? sc->req_min_ms : sc->cfg.hard_max_green_ms;
        uint32_t min_g = sc->cfg.min_green_ms > rmin ? sc->cfg.min_green_ms : rmin;
        uint32_t rmax = sc->req_max_ms > min_g ? sc->req_max_ms : min_g;
        uint32_t max_g = sc->cfg.hard_max_green_ms < rmax ? sc->cfg.hard_max_green_ms : rmax;
        int wants_change = sc->req_phase != sc->phase && elapsed >= min_g;
        int forced = elapsed >= max_g;
        if (wants_change || forced) {
            sc->next_phase = other(sc->phase);
            enter(sc, SC_YELLOW, now);
        }
        break;
    }
    case SC_YELLOW:
        if (elapsed >= sc->cfg.yellow_ms) {
            sc->phase = sc->next_phase;
            enter(sc, SC_ALLRED, now);
        }
        break;
    case SC_ALLRED:
        if (elapsed >= sc->cfg.all_red_ms) enter(sc, SC_GREEN, now);
        break;
    }
}

/* ------------------------------------------------------------------ output */
char sc_lamp(const sc_t *sc, int a)                       /* a: 0=N 1=E 2=S 3=W */
{
    int on_phase;
    if (sc->state == SC_FLASH) return 'F';
    on_phase = (sc->phase == SC_EW) ? (a == 1 || a == 3) : (a == 0 || a == 2);
    if (!on_phase) return 'R';
    if (sc->state == SC_GREEN) return 'G';
    if (sc->state == SC_YELLOW) return 'Y';
    return 'R';
}

const char *sc_state_name(sc_state_t s)
{
    return s == SC_FLASH ? "FLASH" : s == SC_GREEN ? "GREEN" : s == SC_YELLOW ? "YELLOW" : "ALLRED";
}
const char *sc_phase_name(sc_phase_t p) { return p == SC_EW ? "EW" : "NS"; }

int sc_report(const sc_t *sc, char *buf, size_t n)
{
    return snprintf(buf, n, "L,%ld,%s,%s,%c%c%c%c\n", (long)sc->last_seq, sc_state_name(sc->state),
                    sc_phase_name(sc->phase), sc_lamp(sc, 0), sc_lamp(sc, 1), sc_lamp(sc, 2), sc_lamp(sc, 3));
}
