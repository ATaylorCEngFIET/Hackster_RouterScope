# Additional clean files
cmake_minimum_required(VERSION 3.16)

if("${CONFIG}" STREQUAL "" OR "${CONFIG}" STREQUAL "")
  file(REMOVE_RECURSE
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\lwipopts.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\sleep.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\xaxiemacif_hw.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\xemac_ieee_reg.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\xiltimer.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\xlwipconfig.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\include\\xtimer_config.h"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\lib\\liblwip220.a"
  "C:\\GIT\\vek_385_eth\\build_pl_eth\\vitis_fixed\\vek385_pl_eth_platform\\cortexa78_0\\standalone_cortexa78_0\\bsp\\lib\\libxiltimer.a"
  )
endif()
