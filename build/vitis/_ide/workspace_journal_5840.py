# 2026-08-14T20:02:45.585461100
import vitis

client = vitis.create_client()
client.set_workspace(path="vitis")

platform = client.create_platform_component(name = "vek385_router_platform",hw_design = "$COMPONENT_LOCATION/../../vek385_packet_router.xsa",os = "standalone",cpu = "cortexa78_0",domain_name = "standalone_cortexa78_0")

platform = client.get_component(name="vek385_router_platform")
domain = platform.get_domain(name="standalone_cortexa78_0")

status = client.set_embedded_sw_repo(level="LOCAL", path=["C:\GIT\vek_385_eth\build\local_embeddedsw"])

domain = platform.get_domain(name="standalone_cortexa78_0")

status = domain.set_lib(lib_name="lwip220")

status = platform.build()

comp = client.create_app_component(name="packet_router",platform = "$COMPONENT_LOCATION/../vek385_router_platform/export/vek385_router_platform/vek385_router_platform.xpfm",domain = "standalone_cortexa78_0",template = "empty_application")

comp = client.get_component(name="packet_router")
status = comp.import_files(from_loc="$COMPONENT_LOCATION/../../../sw/packet_router", files=["main.c", "packet_router.c", "packet_router.h", "platform.c", "platform.h", "platform_config.h", "router_protocol.h"], dest_dir_in_cmp = "src", is_skip_copy_sources = False)

comp = client.get_component(name="packet_router")
comp.build()

vitis.dispose()

