#include "xuartpsv.h"

XUartPsv_Config XUartPsv_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"arm,pl011", /* compatible */
		0xf1920000, /* reg */
		0x5f5dd19, /* xlnx,clock-freq */
		0x0, /* ModemPinsConnected */
		0x1c200, /* xlnx,baudrate */
		0x4019, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"arm,pl011", /* compatible */
		0xf1930000, /* reg */
		0x5f5dd19, /* xlnx,clock-freq */
		0x0, /* ModemPinsConnected */
		0x1c200, /* xlnx,baudrate */
		0x401a, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	 {
		 NULL
	}
};