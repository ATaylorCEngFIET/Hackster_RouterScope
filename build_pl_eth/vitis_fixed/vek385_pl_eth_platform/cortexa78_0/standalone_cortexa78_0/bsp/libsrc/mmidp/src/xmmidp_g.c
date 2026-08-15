#include "xmmidp.h"

XMmiDp_Config XMmiDp_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"amd,mmi-dptx-1.0", /* compatible */
		0xede00000, /* reg */
		"dp", /* reg-names */
		0x40b2, /* interrupts */
		"dptx", /* interrupt-names */
		0xe2000000, /* interrupt-parent */
		0x0, /* ports */
		0x0, /* xlnx,hdcp-1x */
		0x0, /* xlnx,hdcp-2x */
		0x0, /* xlnx,dptx-streams */
		0x0, /* xlnx,dptx-pixel-mode */
		0x2, /* xlnx,dp-lanes */
		0x0 /* phys */
	},
	 {
		 NULL
	}
};