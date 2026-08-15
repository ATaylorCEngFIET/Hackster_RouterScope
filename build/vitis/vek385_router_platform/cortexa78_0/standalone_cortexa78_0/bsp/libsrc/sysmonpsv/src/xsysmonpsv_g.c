#include "xsysmonpsv.h"

XSysMonPsv_Config XSysMonPsv_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"xlnx,versal-sysmon", /* compatible */
		0xf1270000, /* reg */
		0xffff, /* interrupts */
		0xffff, /* interrupt-parent */
		{
				32, /* reg */
				37, /* reg */
				33, /* reg */
				34, /* reg */
				35, /* reg */
				36, /* reg */
				38, /* reg */
		}, /* child,required */
	},
	 {
		 NULL
	}
};

const char *XSysMonPsv_Supply_Arr[] = {
	"VCCAUX",
	"VCC_SOC",
	"VCCAUX_LPD",
	"VCC_PMC",
	"VCC_PSFP",
	"VCC_PSLP",
	"VP_VN",
};
