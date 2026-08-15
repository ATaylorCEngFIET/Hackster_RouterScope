#!/usr/bin/env python3
"""Create the separate VEK385 A78 standalone/AMD-lwIP PL-Ethernet app."""

import argparse
import os
import shutil
import stat
import subprocess
import sys

import vitis


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--xsa", required=True)
    parser.add_argument("--common-src", required=True)
    parser.add_argument("--variant-src", required=True)
    return parser.parse_args()


def remove_readonly(function, path, error):
    if not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE)
    function(path)


def replace_once(text, old, new, description):
    if text.count(old) != 1:
        raise RuntimeError(f"Unable to patch {description}")
    return text.replace(old, new, 1)


def patch_sdt_hardware_description(dts_path):
    """Correct properties omitted/misreported by the 2026.1 XSA-to-SDT flow."""
    with open(dts_path, encoding="utf-8") as dts_file:
        dts = dts_file.read()

    if "xlnx,include-sg = <0x1>;" not in dts:
        dts = replace_once(
            dts,
            "                        xlnx,sg-include-stscntrl-strm = <0x1>;\n",
            "                        xlnx,include-sg = <0x1>;\n"
            "                        xlnx,sg-include-stscntrl-strm = <0x1>;\n",
            "AXI DMA scatter-gather SDT property",
        )
    dts = replace_once(
        dts,
        "                        xlnx,phyaddr = <0x1>;\n",
        "                        xlnx,phyaddr = <0x2>;\n",
        "VEK385 PL GEM0 PHY address",
    )
    with open(dts_path, "w", encoding="utf-8", newline="\n") as output:
        output.write(dts)


def patch_lwip_axi_ethernet_adapter(local_lwip):
    """Make the AMD adapter fail clearly if MAC/DMA initialization is invalid."""
    source_path = os.path.join(
        local_lwip, "src", "lwip-2.2.0", "contrib", "ports", "xilinx",
        "netif", "xaxiemacif.c",
    )
    with open(source_path, encoding="utf-8") as source_file:
        source = source_file.read()

    source = replace_once(
        source,
        "\tXAxiEthernet_Config *mac_config;\n",
        "\tXAxiEthernet_Config *mac_config;\n\tXStatus status;\n",
        "AXI Ethernet initialization status declaration",
    )
    source = replace_once(
        source,
        "\tmac_config = xaxiemac_lookup_config((unsigned)(UINTPTR)netif->state);\n\n"
        "\tXAxiEthernet_Initialize(&xaxiemacif->axi_ethernet, mac_config,\n"
        "\t\t\t\tmac_config->BaseAddress);\n",
        "\tmac_config = xaxiemac_lookup_config((unsigned)(UINTPTR)netif->state);\n"
        "\tif (mac_config == NULL) {\n"
        "\t\txil_printf(\"ERROR: no AXI Ethernet config for base 0x%08x\\r\\n\",\n"
        "\t\t\t(unsigned)(UINTPTR)netif->state);\n"
        "\t\treturn ERR_IF;\n"
        "\t}\n\n"
        "\tstatus = XAxiEthernet_Initialize(&xaxiemacif->axi_ethernet,\n"
        "\t\t\tmac_config, mac_config->BaseAddress);\n"
        "\tif ((status != XST_SUCCESS) ||\n"
        "\t    (xaxiemacif->axi_ethernet.IsReady != XIL_COMPONENT_IS_READY)) {\n"
        "\t\txil_printf(\"ERROR: AXI Ethernet init failed: status=%d ready=0x%08x\\r\\n\",\n"
        "\t\t\tstatus, xaxiemacif->axi_ethernet.IsReady);\n"
        "\t\treturn ERR_IF;\n"
        "\t}\n",
        "AXI Ethernet initialization checks",
    )
    source = replace_once(
        source,
        "\t\tinit_axi_dma(xemac);\n",
        "\t\tstatus = init_axi_dma(xemac);\n"
        "\t\tif (status != XST_SUCCESS) {\n"
        "\t\t\txil_printf(\"ERROR: AXI DMA init failed: status=%d\\r\\n\", status);\n"
        "\t\t\treturn ERR_IF;\n"
        "\t\t}\n",
        "AXI DMA initialization check",
    )
    source = replace_once(
        source,
        "\t/* initialize the mac */\n\tinit_axiemac(xaxiemacif, netif);\n",
        "\tif (xaxiemacif->axi_ethernet.IsReady != XIL_COMPONENT_IS_READY) {\n"
        "\t\txil_printf(\"ERROR: AXI Ethernet instance lost ready state after DMA init: 0x%08x\\r\\n\",\n"
        "\t\t\txaxiemacif->axi_ethernet.IsReady);\n"
        "\t\treturn ERR_IF;\n"
        "\t}\n"
        "\txil_printf(\"AXI Ethernet ready: MAC=0x%08x DMA=0x%08x\\r\\n\",\n"
        "\t\t(unsigned)xaxiemacif->axi_ethernet.Config.BaseAddress,\n"
        "\t\t(unsigned)xaxiemacif->axi_ethernet.AxiDevBaseAddress);\n\n"
        "\t/* initialize the mac */\n\tinit_axiemac(xaxiemacif, netif);\n",
        "AXI Ethernet ready-state diagnostic",
    )
    source = replace_once(
        source,
        "\tlow_level_init(netif);\n\n\treturn ERR_OK;\n",
        "\treturn low_level_init(netif);\n",
        "lwIP low-level initialization error propagation",
    )
    os.chmod(source_path, stat.S_IREAD | stat.S_IWRITE)
    with open(source_path, "w", encoding="utf-8", newline="\n") as output:
        output.write(source)


def main():
    args = parse_args()
    workspace = os.path.abspath(args.workspace)
    xsa = os.path.abspath(args.xsa)
    common_source = os.path.abspath(args.common_src)
    variant_source = os.path.abspath(args.variant_src)
    for required in (xsa, common_source, variant_source):
        if not os.path.exists(required):
            raise FileNotFoundError(required)

    if os.path.isdir(workspace):
        shutil.rmtree(workspace, onexc=remove_readonly)
    os.makedirs(workspace, exist_ok=True)

    client = vitis.create_client()
    try:
        client.set_workspace(workspace)
        platform_name = "vek385_pl_eth_platform"
        domain_name = "standalone_cortexa78_0"
        platform = client.create_platform_component(
            name=platform_name,
            hw_design=xsa,
            os="standalone",
            cpu="cortexa78_0",
            domain_name=domain_name,
        )
        domain = platform.get_domain(domain_name)

        # Use AMD's installed lwip220 package. Only a build-local metadata copy
        # is made to work around its 2026.1 BOM/core-name indexing defects and
        # to select AXI Ethernet rather than the unrelated PS GEM instance.
        installed_lwip = os.path.join(
            os.environ.get("XILINX_VITIS", r"C:\AMDDesignTools\2026.1\Vitis"),
            "data", "embeddedsw", "ThirdParty", "sw_services", "lwip220_v1_4",
        )
        if not os.path.isdir(installed_lwip):
            raise FileNotFoundError(installed_lwip)
        local_repo = os.path.join(
            os.path.dirname(workspace),
            f"local_embeddedsw_{os.path.basename(workspace)}",
        )
        if os.path.isdir(local_repo):
            shutil.rmtree(local_repo, onexc=remove_readonly)
        local_lwip = os.path.join(local_repo, "sw_services", "lwip220_v1_4")
        os.makedirs(os.path.dirname(local_lwip), exist_ok=True)
        shutil.copytree(installed_lwip, local_lwip)

        metadata_path = os.path.join(local_lwip, "data", "lwip220.yaml")
        with open(metadata_path, encoding="utf-8-sig") as metadata_file:
            metadata = metadata_file.read()
        processor_marker = "  - cortexa78\n"
        if processor_marker not in metadata:
            raise RuntimeError("Unable to patch lwip220 supported_processors")
        metadata = metadata.replace(
            processor_marker, processor_marker + "  - cortexa78_0\n", 1
        )
        dependency_start = metadata.find("\ndepends:\n")
        examples_start = metadata.find("\nexamples:\n", dependency_start)
        if dependency_start < 0 or examples_start < 0:
            raise RuntimeError("Unable to patch lwip220 dependency metadata")
        metadata = (
            metadata[:dependency_start]
            + """
depends:
  axiethernet:
    - reg
    - interrupts
    - xlnx,txcsum
    - xlnx,rxcsum
    - axistream-connected
"""
            + metadata[examples_start:]
        )
        os.chmod(metadata_path, stat.S_IREAD | stat.S_IWRITE)
        with open(metadata_path, "w", encoding="utf-8", newline="\n") as output:
            output.write(metadata)
        patch_lwip_axi_ethernet_adapter(local_lwip)

        client.set_embedded_sw_repo(level="LOCAL", path=local_repo)
        applicable = {item["name"] for item in domain.get_applicable_libs()}
        if "lwip220" not in applicable:
            raise RuntimeError("AMD lwip220 is not applicable to AXI Ethernet")

        bsp_metadata_path = os.path.join(
            workspace, platform_name, "cortexa78_0", domain_name, "bsp", "bsp.yaml"
        )
        with open(bsp_metadata_path, encoding="utf-8") as bsp_file:
            bsp_metadata = bsp_file.read()
        if bsp_metadata.count("driver: axiethernet") != 1:
            raise RuntimeError("Expected exactly one AXI Ethernet BSP instance")
        if bsp_metadata.count("driver: axidma") != 1:
            raise RuntimeError("Expected exactly one AXI DMA BSP instance")

        bsp_dir = os.path.dirname(bsp_metadata_path)
        dts_path = os.path.join(
            bsp_dir, "hw_artifacts", "cortexa78_0_baremetal.dts"
        )
        patch_sdt_hardware_description(dts_path)
        repo_metadata_path = os.path.join(workspace, "_ide", ".wsdata", ".repo.yaml")
        lopper = os.path.join(
            os.environ.get("XILINX_VITIS", r"C:\AMDDesignTools\2026.1\Vitis"),
            "bin", "lopper.bat",
        )
        subprocess.run(
            [
                lopper, "--werror", "-f", "-O", bsp_dir,
                os.path.join(bsp_dir, "hw_artifacts", "cortexa78_0_baremetal.dts"),
                "--", "baremetal_getsupported_comp_xlnx", "cortexa78_0",
                repo_metadata_path,
            ],
            cwd=bsp_dir,
            check=True,
        )
        with open(os.path.join(bsp_dir, "lib_list.yaml"), encoding="utf-8") as file:
            if "lwip220:" not in file.read():
                raise RuntimeError("lwip220 is missing from the BSP catalog")
        domain.set_lib(lib_name="lwip220")
        dma_config_path = os.path.join(
            bsp_dir, "libsrc", "axidma", "src", "xaxidma_g.c"
        )
        with open(dma_config_path, encoding="utf-8") as dma_config_file:
            dma_config = dma_config_file.read()
        dma_config = replace_once(
            dma_config,
            "\t\t0x0, /* xlnx,include-sg */\n",
            "\t\t0x1, /* xlnx,include-sg */\n",
            "generated AXI DMA scatter-gather configuration",
        )
        os.chmod(dma_config_path, stat.S_IREAD | stat.S_IWRITE)
        with open(dma_config_path, "w", encoding="utf-8", newline="\n") as output:
            output.write(dma_config)
        mac_config_path = os.path.join(
            bsp_dir, "libsrc", "axiethernet", "src", "xaxiethernet_g.c"
        )
        with open(mac_config_path, encoding="utf-8") as mac_config_file:
            mac_config = mac_config_file.read()
        mac_config = replace_once(
            mac_config,
            "\t\t0x1, /* xlnx,phyaddr */\n",
            "\t\t0x2, /* xlnx,phyaddr */\n",
            "generated VEK385 PL GEM0 PHY address",
        )
        os.chmod(mac_config_path, stat.S_IREAD | stat.S_IWRITE)
        with open(mac_config_path, "w", encoding="utf-8", newline="\n") as output:
            output.write(mac_config)
        platform.build()

        dma_config_path = os.path.join(
            bsp_dir, "libsrc", "axidma", "src", "xaxidma_g.c"
        )
        with open(dma_config_path, encoding="utf-8") as dma_config_file:
            dma_config = dma_config_file.read()
        if "0x1, /* xlnx,include-sg */" not in dma_config:
            raise RuntimeError(
                "Generated AXI DMA config does not enable scatter-gather"
            )
        with open(mac_config_path, encoding="utf-8") as mac_config_file:
            mac_config = mac_config_file.read()
        if "0x2, /* xlnx,phyaddr */" not in mac_config:
            raise RuntimeError("Generated AXI Ethernet config has wrong PHY address")

        platform_xpfm = client.find_platform_in_repos(platform_name)
        if not platform_xpfm:
            raise RuntimeError("Generated PL Ethernet platform was not found")
        app = client.create_app_component(
            name="packet_router_pl_eth",
            platform=platform_xpfm,
            domain=domain_name,
            template="empty_application",
        )

        common_files = sorted(
            name for name in os.listdir(common_source)
            if name.endswith((".c", ".h"))
            and name not in {"main.c", "platform_config.h"}
        )
        variant_files = ["main.c", "platform_config.h"]
        app.import_files(
            from_loc=common_source,
            files=common_files,
            dest_dir_in_cmp="src",
            is_skip_copy_sources=False,
        )
        app.import_files(
            from_loc=variant_source,
            files=variant_files,
            dest_dir_in_cmp="src",
            is_skip_copy_sources=False,
        )
        user_config_path = os.path.join(
            workspace, "packet_router_pl_eth", "src", "UserConfig.cmake"
        )
        with open(user_config_path, encoding="utf-8") as config_file:
            user_config = config_file.read()
        user_config = replace_once(
            user_config,
            "set(USER_COMPILE_OPTIMIZATION_LEVEL -O0)",
            "set(USER_COMPILE_OPTIMIZATION_LEVEL -O2)",
            "application optimization level",
        )
        user_config = replace_once(
            user_config,
            "set(USER_COMPILE_DEBUG_LEVEL -g3)",
            "set(USER_COMPILE_DEBUG_LEVEL )",
            "application debug level",
        )
        with open(user_config_path, "w", encoding="utf-8", newline="\n") as output:
            output.write(user_config)
        app.build()

        elf_path = os.path.join(
            workspace, "packet_router_pl_eth", "build", "packet_router_pl_eth.elf"
        )
        if not os.path.isfile(elf_path):
            raise RuntimeError("PL Ethernet application build did not produce an ELF")
        print("Vitis platform:", platform_xpfm, flush=True)
        print("Application ELF:", elf_path, flush=True)
    finally:
        vitis.dispose()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        raise
