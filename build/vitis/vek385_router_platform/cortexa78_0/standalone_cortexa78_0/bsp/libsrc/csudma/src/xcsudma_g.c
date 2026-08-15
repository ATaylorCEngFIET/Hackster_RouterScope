#include "xcsudma.h"

XCsuDma_Config XCsuDma_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"xlnx,zynqmp-csudma-1.0", /* compatible */
		0xf11c0000, /* reg */
		0x1, /* xlnx,dma-type */
		0x40e0, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"xlnx,zynqmp-csudma-1.0", /* compatible */
		0xf11d0000, /* reg */
		0x2, /* xlnx,dma-type */
		0x40e1, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"amd,versal2-asudma-1.0", /* compatible */
		0xebe8c000, /* reg */
		0x3, /* xlnx,dma-type */
		0x40be, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	 {
		 NULL
	}
};