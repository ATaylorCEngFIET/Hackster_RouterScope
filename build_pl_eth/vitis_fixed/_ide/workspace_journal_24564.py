# 2026-08-15T17:38:10.003389
import vitis

client = vitis.create_client()
client.set_workspace(path="vitis_fixed")

platform = client.create_platform_component(name = "vek385_pl_eth_platform",hw_design = "$COMPONENT_LOCATION/../../vek385_pl_eth_router.xsa",os = "standalone",cpu = "cortexa78_0",domain_name = "standalone_cortexa78_0")

platform = client.get_component(name="vek385_pl_eth_platform")
domain = platform.get_domain(name="standalone_cortexa78_0")

status = client.set_embedded_sw_repo(level="LOCAL", path=["C:\GIT\vek_385_eth\build_pl_eth\local_embeddedsw_vitis_fixed"])

domain = platform.get_domain(name="standalone_cortexa78_0")

status = domain.set_lib(lib_name="lwip220")

status = platform.build()

comp = client.create_app_component(name="packet_router_pl_eth",platform = "$COMPONENT_LOCATION/../vek385_pl_eth_platform/export/vek385_pl_eth_platform/vek385_pl_eth_platform.xpfm",domain = "standalone_cortexa78_0",template = "empty_application")

comp = client.get_component(name="packet_router_pl_eth")
status = comp.import_files(from_loc="$COMPONENT_LOCATION/../../../sw/packet_router", files=["packet_router.c", "packet_router.h", "platform.c", "platform.h", "router_protocol.h"], dest_dir_in_cmp = "src", is_skip_copy_sources = False)

status = comp.import_files(from_loc="$COMPONENT_LOCATION/../../../sw/packet_router_pl_eth", files=["main.c", "platform_config.h"], dest_dir_in_cmp = "src", is_skip_copy_sources = False)

comp = client.get_component(name="packet_router_pl_eth")
comp.build()

vitis.dispose()

