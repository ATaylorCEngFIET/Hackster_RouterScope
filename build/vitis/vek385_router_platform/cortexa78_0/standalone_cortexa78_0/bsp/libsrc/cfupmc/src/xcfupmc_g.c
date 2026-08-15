#include "xcfupmc.h"

XCfupmc_Config XCfupmc_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"xlnx,pmc-cfu-apb-11.0", /* compatible */
		0xf12b0000 /* reg */
	},
	 {
		 NULL
	}
};