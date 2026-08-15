#ifndef ROUTER_PLATFORM_H
#define ROUTER_PLATFORM_H

#include "xil_types.h"

void init_platform(void);
void cleanup_platform(void);
u64 get_time_ms(void);

#endif
