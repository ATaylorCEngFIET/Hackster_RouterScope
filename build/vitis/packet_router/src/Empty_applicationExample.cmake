set(NoC_C2_C3_ddr_memory_DDR_CH_1 "0x50000000000;0x200000000")
set(NoC_C0_C1_ddr_memory_DDR_LOW_1 "0x800000000;0x180000000")
set(NoC_C4_ddr_memory_DDR_CH_1A "0x60000000000;0x100000000")
set(NoC_C0_C1_ddr_memory_DDR_LOW_0 "0x0;0x80000000")
set(ps_wizard_0_ps11_0_ocm_ram_0_memory_0 "0xbbf00000;0x80000")
set(ps_wizard_0_ps11_0_ocm_ram_1_memory_1 "0xbbf80000;0x80000")
set(ps_wizard_0_ps11_0_ocm_ram_2_memory_2 "0xbbe00000;0x80000")
set(ps_wizard_0_ps11_0_ocm_ram_3_memory_3 "0xbbe80000;0x80000")
set(axi_bram_ctrl_0_memory_0 "0xb0000000;0x2000")
set(DDR NoC_C0_C1_ddr_memory_DDR_LOW_0)
set(CODE NoC_C0_C1_ddr_memory_DDR_LOW_0)
set(DATA NoC_C0_C1_ddr_memory_DDR_LOW_0)
set(TOTAL_MEM_CONTROLLERS "NoC_C2_C3_ddr_memory_DDR_CH_1;NoC_C0_C1_ddr_memory_DDR_LOW_1;NoC_C4_ddr_memory_DDR_CH_1A;NoC_C0_C1_ddr_memory_DDR_LOW_0;ps_wizard_0_ps11_0_ocm_ram_0_memory_0;ps_wizard_0_ps11_0_ocm_ram_1_memory_1;ps_wizard_0_ps11_0_ocm_ram_2_memory_2;ps_wizard_0_ps11_0_ocm_ram_3_memory_3;axi_bram_ctrl_0_memory_0")
set(MEMORY_SECTION "MEMORY
{
	NoC_C2_C3_ddr_memory_DDR_CH_1 : ORIGIN = 0x50000000000, LENGTH = 0x200000000
	NoC_C0_C1_ddr_memory_DDR_LOW_1 : ORIGIN = 0x800000000, LENGTH = 0x180000000
	NoC_C4_ddr_memory_DDR_CH_1A : ORIGIN = 0x60000000000, LENGTH = 0x100000000
	NoC_C0_C1_ddr_memory_DDR_LOW_0 : ORIGIN = 0x0, LENGTH = 0x80000000
	ps_wizard_0_ps11_0_ocm_ram_0_memory_0 : ORIGIN = 0xbbf00000, LENGTH = 0x80000
	ps_wizard_0_ps11_0_ocm_ram_1_memory_1 : ORIGIN = 0xbbf80000, LENGTH = 0x80000
	ps_wizard_0_ps11_0_ocm_ram_2_memory_2 : ORIGIN = 0xbbe00000, LENGTH = 0x80000
	ps_wizard_0_ps11_0_ocm_ram_3_memory_3 : ORIGIN = 0xbbe80000, LENGTH = 0x80000
	axi_bram_ctrl_0_memory_0 : ORIGIN = 0xb0000000, LENGTH = 0x2000
}")
set(STACK_SIZE 0x2000)
set(HEAP_SIZE 0x2000)
