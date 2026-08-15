#include "xdcsub.h"

XDcSub_Config XDcSub_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"amd,mmi-dc-1.0", /* compatible */
		0xedd00000, /* reg */
		"dp", /* reg-names */
		0x40b3, /* interrupts */
		0xe2000000, /* interrupt-parent */
		0x0, /* ports */
		"DC_Functional", /* xlnx,dc-operating-mode */
		"Non_Live", /* xlnx,dc-presentation-mode */
		0x0, /* xlnx,dc-live-video-select */
		0x0, /* xlnx,dc-live-video01-mode */
		0x0, /* xlnx,dc-live-video02-mode */
		0x0, /* xlnx,dc-live-video-alpha-en */
		0x0, /* xlnx,dc-live-video-sdp-en */
		0x0, /* xlnx,dc-streams */
		0x0, /* xlnx,dc-stream0-mode */
		0x0, /* xlnx,dc-stream0-pixel-mode */
		0x0, /* xlnx,dc-stream0-sdp-en */
		0x0, /* xlnx,dc-stream1-mode */
		0x0, /* xlnx,dc-stream1-pixel-mode */
		0x0, /* xlnx,dc-stream1-sdp-en */
		0x0, /* xlnx,dc-stream2-mode */
		0x0, /* xlnx,dc-stream2-pixel-mode */
		0x0, /* xlnx,dc-stream2-sdp-en */
		0x0, /* xlnx,dc-stream3-mode */
		0x0, /* xlnx,dc-stream3-pixel-mode */
		0x0 /* xlnx,dc-stream3-sdp-en */
	},
	 {
		 NULL
	}
};