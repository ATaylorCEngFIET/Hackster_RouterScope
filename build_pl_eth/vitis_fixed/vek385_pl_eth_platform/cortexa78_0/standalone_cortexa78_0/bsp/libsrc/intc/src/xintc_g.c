#include "xintc.h"

XIntc_Config XIntc_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"xlnx,axi-intc-4.1", /* compatible */
		0xb2060000, /* reg */
		0x0, /* xlnx,kind-of-intr */
		0x0, /* xlnx,is-fast */
		0x10, /* xlnx,ivar-rst-val */
		0x3, /* xlnx,num-intr-inputs */
		0x20, /* xlnx,addr-width */
		0x0, /* options */
		0x0, /* xlnx,intc-type */
		{{0U}}, /* Handler-table */
		0x0, /* xlnx,num-sw-intr */
		0x4068, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	 {
		 NULL
	}
};