#!/usr/bin/env python3
"""Create the VEK385 standalone/lwIP platform and packet-router app."""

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
    parser.add_argument("--app-src", required=True)
    return parser.parse_args()


def remove_readonly(function, path, error):
    """Let shutil remove read-only files exported by the AMD platform tools."""
    if not isinstance(error, PermissionError):
        raise error
    os.chmod(path, stat.S_IWRITE)
    function(path)


def main():
    args = parse_args()
    workspace = os.path.abspath(args.workspace)
    xsa = os.path.abspath(args.xsa)
    source = os.path.abspath(args.app_src)
    if not os.path.isfile(xsa):
        raise FileNotFoundError(xsa)
    if not os.path.isdir(source):
        raise FileNotFoundError(source)

    if os.path.isdir(workspace):
        shutil.rmtree(workspace, onexc=remove_readonly)
    os.makedirs(workspace, exist_ok=True)

    client = vitis.create_client()
    try:
        client.set_workspace(workspace)
        platform_name = "vek385_router_platform"
        domain_name = "standalone_cortexa78_0"
        platform = client.create_platform_component(
            name=platform_name,
            hw_design=xsa,
            os="standalone",
            cpu="cortexa78_0",
            domain_name=domain_name,
        )
        domain = platform.get_domain(domain_name)

        # The Vitis 2026.1 lwip220 YAML has a UTF-8 BOM that its repository
        # scanner rejects, and omits the cortexa78_0 core-instance identifier.
        # Correct both in a build-local package and leave the installed AMD
        # repository untouched.
        installed_lwip = os.path.join(
            os.environ.get("XILINX_VITIS", r"C:\AMDDesignTools\2026.1\Vitis"),
            "data",
            "embeddedsw",
            "ThirdParty",
            "sw_services",
            "lwip220_v1_4",
        )
        if not os.path.isdir(installed_lwip):
            raise FileNotFoundError(installed_lwip)
        local_repo = os.path.join(os.path.dirname(workspace), "local_embeddedsw")
        if os.path.isdir(local_repo):
            shutil.rmtree(local_repo, onexc=remove_readonly)
        local_lwip = os.path.join(
            local_repo,
            "sw_services",
            "lwip220_v1_4",
        )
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
  emacps:
    - reg
    - interrupts
"""
            + metadata[examples_start:]
        )
        os.chmod(metadata_path, stat.S_IREAD | stat.S_IWRITE)
        with open(metadata_path, "w", encoding="utf-8", newline="\n") as metadata_file:
            metadata_file.write(metadata)
        client.set_embedded_sw_repo(level="LOCAL", path=local_repo)
        applicable = {
            item["name"] for item in domain.get_applicable_libs()
        }
        if "lwip220" not in applicable:
            raise RuntimeError(
                "Corrected local lwip220 package was not indexed as an "
                "applicable Cortex-A78 library"
            )
        bsp_metadata_path = os.path.join(
            workspace,
            platform_name,
            "cortexa78_0",
            domain_name,
            "bsp",
            "bsp.yaml",
        )
        with open(bsp_metadata_path, encoding="utf-8") as bsp_metadata_file:
            bsp_metadata = bsp_metadata_file.read()
        if bsp_metadata.count("driver: emacps") != 1:
            raise RuntimeError("Expected exactly one emacps instance in the BSP")

        # The component's catalog was generated before the local repository was
        # registered, so regenerate it before asking Empyro to add lwip220.
        bsp_dir = os.path.dirname(bsp_metadata_path)
        repo_metadata_path = os.path.join(
            workspace, "_ide", ".wsdata", ".repo.yaml"
        )
        lopper = os.path.join(
            os.environ.get("XILINX_VITIS", r"C:\AMDDesignTools\2026.1\Vitis"),
            "bin",
            "lopper.bat",
        )
        subprocess.run(
            [
                lopper,
                "--werror",
                "-f",
                "-O",
                bsp_dir,
                os.path.join(bsp_dir, "hw_artifacts", "cortexa78_0_baremetal.dts"),
                "--",
                "baremetal_getsupported_comp_xlnx",
                "cortexa78_0",
                repo_metadata_path,
            ],
            cwd=bsp_dir,
            check=True,
        )
        with open(os.path.join(bsp_dir, "lib_list.yaml"), encoding="utf-8") as file:
            if "lwip220:" not in file.read():
                raise RuntimeError("lwip220 is missing from the BSP catalog")
        domain.set_lib(lib_name="lwip220")
        platform.build()

        platform_xpfm = client.find_platform_in_repos(platform_name)
        if not platform_xpfm:
            raise RuntimeError("Generated platform was not found in Vitis repositories")

        app = client.create_app_component(
            name="packet_router",
            platform=platform_xpfm,
            domain=domain_name,
            template="empty_application",
        )
        files = sorted(
            name for name in os.listdir(source)
            if name.endswith((".c", ".h"))
        )
        app.import_files(
            from_loc=source,
            files=files,
            dest_dir_in_cmp="src",
            is_skip_copy_sources=False,
        )
        app.build()
        elf_path = os.path.join(
            workspace, "packet_router", "build", "packet_router.elf"
        )
        if not os.path.isfile(elf_path):
            raise RuntimeError("packet_router application build did not produce an ELF")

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
