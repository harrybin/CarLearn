"""Validate packaged dependencies and resolve interop from the installed bundle."""

import ctypes
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

from learnontheroad_desktop.i18n import tr

ASSEMBLIES = ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll")
NETFX_BRIDGE = "learnontheroad_desktop/netfx/LearnOnTheRoad.NetFxBridge.dll"
# IMAGE_FILE_MACHINE_* values reported by IsWow64Process2.
_MACHINES = {0x8664: "x64", 0xAA64: "arm64", 0x014C: "x86"}


@dataclass(frozen=True)
class Requirement:
    """Windows and .NET Framework minimum for one Studio build architecture."""

    windows_build: int
    windows: str
    net_release: int
    net: str


# Native .NET Framework on ARM64 starts with 4.8.1, which is only available for Windows 11.
REQUIREMENTS = {
    "x64": Requirement(10240, "Windows 10/11", 394802, "4.6.2"),
    "arm64": Requirement(22000, "Windows 11", 533320, "4.8.1"),
}


def architecture_name(machine: str) -> str:
    """Map platform.machine()/PE machine names to Studio's x64/arm64 build names."""
    name = {"amd64": "x64", "x86_64": "x64", "x64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine.lower())
    if name is None:
        raise RuntimeError(tr("runtime.windows", arch=machine or "?", windows="Windows 10/11"))
    return name


def process_architecture() -> str:
    return architecture_name(platform.machine())


def native_architecture() -> str:
    """The OS architecture; platform.machine() reports AMD64 for x64 processes emulated on ARM64."""
    if sys.platform != "win32":
        return process_architecture()
    process_machine = ctypes.c_ushort()
    native_machine = ctypes.c_ushort()
    kernel32 = ctypes.windll.kernel32
    current = kernel32.GetCurrentProcess
    current.restype = ctypes.c_void_p
    probe = getattr(kernel32, "IsWow64Process2", None)
    if probe is None:
        return process_architecture()
    probe.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ushort), ctypes.POINTER(ctypes.c_ushort)]
    if not probe(current(), ctypes.byref(process_machine), ctypes.byref(native_machine)):
        return process_architecture()
    return _MACHINES.get(native_machine.value, "unknown")


def bundled_interop(root: Path, name: str) -> Path:
    if name in ("win-x64", "win-x86", "win-arm64"):
        path = root / "webview" / "lib" / "runtimes" / name / "native"
        required = path / "WebView2Loader.dll"
    elif name in (*ASSEMBLIES, "WebBrowserInterop.dll"):
        name = "WebBrowserInterop.x64.dll" if name == "WebBrowserInterop.dll" else name
        path = root / "webview" / "lib" / name
        required = path
    else:
        raise ValueError(tr("runtime.assembly", name=name))
    if not required.is_file():
        raise RuntimeError(tr("runtime.assembly", name=required.name))
    return path


def validate_bundle(
    root: Path, *, python: tuple[int, int] = (3, 12), bits: int = 64, architecture: str = "x64"
) -> None:
    if python != (3, 12) or bits != 64 or architecture not in REQUIREMENTS:
        raise RuntimeError(tr("runtime.python", arch=architecture))
    required = ["python312.dll", "pythonnet/runtime/Python.Runtime.dll"]
    if architecture == "arm64":
        required.append(NETFX_BRIDGE)
    for name in required:
        if not (root / name).is_file():
            raise RuntimeError(tr("runtime.assembly", name=name))
    for name in (*ASSEMBLIES, f"win-{architecture}"):
        bundled_interop(root, name)


def check_windows(architecture: str, native: str, build: int) -> Requirement:
    """Reject OS/build combinations the bundle cannot run on, naming the setup that fits."""
    requirement = REQUIREMENTS.get(architecture)
    if requirement is None:
        raise RuntimeError(tr("runtime.windows", arch=architecture, windows="Windows 10/11"))
    # x64 Studio also runs emulated on Windows 11 ARM64; ARM64 Studio needs an ARM64 OS.
    if build < requirement.windows_build or native not in ({"x64", "arm64"} if architecture == "x64" else {"arm64"}):
        raise RuntimeError(tr("runtime.windows", arch=architecture, windows=requirement.windows))
    return requirement


def configure_windows_runtime() -> None:
    if sys.platform != "win32":
        return
    windows = sys.getwindowsversion()
    architecture = process_architecture()
    requirement = check_windows(architecture, native_architecture(), windows.build if windows.major >= 10 else 0)
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full") as key:
            release, _ = winreg.QueryValueEx(key, "Release")
        if int(release) < requirement.net_release:
            raise RuntimeError(tr("runtime.net", version=requirement.net))
    except OSError as error:
        raise RuntimeError(tr("runtime.net", version=requirement.net)) from error
    if not getattr(sys, "frozen", False):
        if architecture == "arm64":
            _install_netfx_host(Path(__file__).resolve().parent / "netfx" / "LearnOnTheRoad.NetFxBridge.dll")
        return
    root = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    validate_bundle(
        root, python=sys.version_info[:2], bits=ctypes.sizeof(ctypes.c_void_p) * 8, architecture=architecture
    )
    if architecture == "arm64":
        _install_netfx_host(root / NETFX_BRIDGE)
    import webview.util

    # Frozen module __file__ paths are not a reliable data-root contract.
    # Use the exact layout generated by --collect-all webview instead.
    webview.util.interop_dll_path = lambda dll_name: str(bundled_interop(root, dll_name))
    loader = ctypes.WinDLL(str(bundled_interop(root, f"win-{architecture}") / "WebView2Loader.dll"))
    probe = loader.GetAvailableCoreWebView2BrowserVersionString
    probe.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_void_p)]
    probe.restype = ctypes.c_long
    version = ctypes.c_void_p()
    if probe(None, ctypes.byref(version)) != 0 or not version.value:
        raise RuntimeError(tr("runtime.webview"))
    ctypes.windll.ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ctypes.windll.ole32.CoTaskMemFree(version)


def _install_netfx_host(bridge: Path) -> None:
    """Load pythonnet into native ARM64 .NET Framework; clr-loader has no ARM64 loader."""
    if not bridge.is_file():
        raise RuntimeError(tr("runtime.assembly", name=bridge.name))
    from learnontheroad_desktop import netfx_host

    try:
        netfx_host.install(bridge)
    except OSError as error:
        raise RuntimeError(tr("runtime.net", version=REQUIREMENTS["arm64"].net)) from error
