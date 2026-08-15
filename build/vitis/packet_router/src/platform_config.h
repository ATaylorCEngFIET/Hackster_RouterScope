#ifndef PLATFORM_CONFIG_H
#define PLATFORM_CONFIG_H

#include "xparameters.h"

/* GEM0 is the hardened PS Ethernet controller connected to VEK385 J52. */
#if defined(XPAR_XEMACPS_0_BASEADDR)
#define PLATFORM_EMAC_BASEADDR XPAR_XEMACPS_0_BASEADDR
#else
#error "The generated BSP does not expose PS GEM0 as XPAR_XEMACPS_0_BASEADDR"
#endif

#define PLATFORM_VERSAL_NET

#endif
