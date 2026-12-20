/* Test driver for safe_core.c. Reads commands on stdin, prints the state after each.
 *   B <now_ms> <hex bytes>   feed bytes (hex, e.g. 24462c...0a)
 *   T <now_ms>               tick
 * Output per command:  <STATE> <PHASE> <last_seq> <NESW> <flash_count>
 */
#include <stdio.h>
#include <string.h>
#include "../safe_controller/safe_core.h"

int main(void)
{
    sc_t sc;
    char cmd[8], hex[512];
    unsigned long now;
    sc_init(&sc, NULL, 0u);
    while (scanf("%7s %lu", cmd, &now) == 2) {
        if (cmd[0] == 'B') {
            size_t i, n;
            if (scanf("%511s", hex) != 1) break;
            n = strlen(hex) / 2;
            for (i = 0; i < n; i++) {
                unsigned v;
                sscanf(hex + 2 * i, "%2x", &v);
                sc_feed_byte(&sc, (uint32_t)now, (uint8_t)v);
            }
        } else {
            sc_tick(&sc, (uint32_t)now);
        }
        printf("%s %s %ld %c%c%c%c %lu\n", sc_state_name(sc.state), sc_phase_name(sc.phase), (long)sc.last_seq,
               sc_lamp(&sc, 0), sc_lamp(&sc, 1), sc_lamp(&sc, 2), sc_lamp(&sc, 3), (unsigned long)sc.flash_count);
    }
    return 0;
}
