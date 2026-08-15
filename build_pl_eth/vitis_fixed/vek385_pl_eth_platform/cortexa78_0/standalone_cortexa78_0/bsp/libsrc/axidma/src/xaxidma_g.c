#include "xaxidma.h"

XAxiDma_Config XAxiDma_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"xlnx,eth-dma", /* compatible */
		0xb2050000, /* reg */
		0x1, /* xlnx,sg-include-stscntrl-strm */
		0x1, /* xlnx,include-mm2s */
		0x1, /* xlnx,include-mm2s-dre */
		0x40, /* xlnx,mm2s-data-width */
		0x1, /* xlnx,include-s2mm */
		0x1, /* xlnx,include-s2mm-dre */
		0x40, /* xlnx,s2mm-data-width */
		0x1, /* xlnx,include-sg */
		0x1, /* xlnx,num-mm2s-channels */
		0x1, /* xlnx,num-s2mm-channels */
		0x40, /* xlnx,mm2s-burst-size */
		0x40, /* xlnx,s2mm-burst-size */
		0x0, /* xlnx,micro-dma */
		0x20, /* xlnx,addrwidth */
		0xe, /* xlnx,sg-length-width */
		{0x2001,  0x2002}, /* interrupts */
		0xb2060001 /* interrupt-parent */
	},
	 {
		 NULL
	}
};