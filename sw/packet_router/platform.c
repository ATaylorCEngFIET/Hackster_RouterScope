/*
 * Minimal standalone platform support derived from AMD's BSD-licensed
 * lwip_udp_perf_server application template in Vivado/Vitis 2026.1.
 */
#include "platform.h"

#include "xil_cache.h"
#include "xinterrupt_wrap.h"
#include "xiltimer.h"

#define TIMER_INTERVAL_MS 50U

static volatile u64 g_timer_ticks;

static void timer_handler(
    void *callback_ref __attribute__((unused)),
    u32 timer_number __attribute__((unused)))
{
    g_timer_ticks++;
}

void init_platform(void)
{
    Xil_ICacheEnable();
    Xil_DCacheEnable();
    XTimer_SetInterval(TIMER_INTERVAL_MS);
    XTimer_SetHandler(timer_handler, NULL, XINTERRUPT_DEFAULT_PRIORITY);
}

void cleanup_platform(void)
{
    Xil_DCacheDisable();
    Xil_ICacheDisable();
}

u64 get_time_ms(void)
{
    return g_timer_ticks * TIMER_INTERVAL_MS;
}
