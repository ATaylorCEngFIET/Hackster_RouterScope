#include "xttcps.h"

XTtcPs_Config XTtcPs_ConfigTable[] __attribute__ ((section (".drvcfg_sec"))) = {

	{
		"cdns,ttc", /* compatible */
		0xf1e60000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402b}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e60004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402b}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e60008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402b}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e70000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402c}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e70004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402c}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e70008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402c}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e80000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402d}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e80004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402d}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e80008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402d}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e90000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402e}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e90004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402e}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1e90008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402e}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ea0000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402f}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ea0004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402f}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ea0008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x402f}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1eb0000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4030}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1eb0004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4030}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1eb0008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4030}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ec0000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4031}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ec0004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4031}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ec0008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4031}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ed0000, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4032}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ed0004, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4032}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	{
		"cdns,ttc", /* compatible */
		0xf1ed0008, /* reg */
		0x8f0cba9, /* xlnx,clock-freq */
		{0x4032}, /* interrupts */
		0xe2000000 /* interrupt-parent */
	},
	 {
		 NULL
	}
};