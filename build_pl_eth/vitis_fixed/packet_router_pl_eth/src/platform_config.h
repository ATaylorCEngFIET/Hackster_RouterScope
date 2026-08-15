#ifndef PLATFORM_CONFIG_H
#define PLATFORM_CONFIG_H

#include "xparameters.h"

/* AXI Ethernet configured for 1 Gb/s operation on VEK385 PL GEM0 / J53B. */
#if defined(XPAR_AXIETHERNET_0_BASEADDR)
#define PLATFORM_EMAC_BASEADDR XPAR_AXIETHERNET_0_BASEADDR
#elif defined(XPAR_XAXIETHERNET_0_BASEADDR)
#define PLATFORM_EMAC_BASEADDR XPAR_XAXIETHERNET_0_BASEADDR
#else
#error "The generated BSP does not expose AXI Ethernet instance 0"
#endif

#define PLATFORM_VERSAL_NET
#define PLATFORM_EMAC_IS_PL
#define PLATFORM_PHY_ADDRESS 2U

#endif
