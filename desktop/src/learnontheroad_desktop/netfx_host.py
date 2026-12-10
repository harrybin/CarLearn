"""Native .NET Framework 4.8.1 host for pythonnet where clr-loader ships no loader DLL (Windows ARM64).

clr-loader 0.3.1 publishes ``ClrLoader.dll`` for x86 and amd64 only, so an ARM64 Python process cannot load
the .NET Framework through it. This module starts the in-box .NET Framework through its documented COM hosting
API (``mscoree``) and reaches pythonnet's loader entry points via a small AnyCPU bridge assembly.
"""

import ctypes
import os
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clr_loader.types import Runtime, RuntimeInfo, StrOrPath

BRIDGE_DLL = "LearnOnTheRoad.NetFxBridge.dll"
BRIDGE_TYPE = "LearnOnTheRoad.NetFx.Bridge"
FRAMEWORK = "v4.0.30319"

_CLSID_META_HOST = "9280188d-0e8e-4867-b30c-7fa83884e8de"
_IID_META_HOST = "d332db9e-b9b3-4125-8207-a14884f53216"
_IID_RUNTIME_INFO = "bd39d1d2-ba2f-486a-89b0-b4b0cb466891"
_CLSID_RUNTIME_HOST = "90f1a06e-7712-4762-86b5-7a5eba6bdb02"
_IID_RUNTIME_HOST = "90f1a06c-7712-4762-86b5-7a5eba6bdb02"


class _Guid(ctypes.Structure):
    _fields_ = [
        ("data1", ctypes.c_uint32),
        ("data2", ctypes.c_uint16),
        ("data3", ctypes.c_uint16),
        ("data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> _Guid:
    return _Guid.from_buffer_copy(uuid.UUID(text).bytes_le)


def _method(instance: ctypes.c_void_p, index: int, *argtypes: Any) -> Callable[..., Any]:
    """Bind COM vtable slot ``index``; failing HRESULTs raise OSError."""
    table = ctypes.cast(instance, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    function = prototype(table[index])
    return lambda *args: function(instance, *args)


def _start_runtime_host() -> ctypes.c_void_p:
    pointer = ctypes.POINTER(ctypes.c_void_p)
    guid = ctypes.POINTER(_Guid)
    meta_host = ctypes.c_void_p()
    create = ctypes.WinDLL("mscoree").CLRCreateInstance
    create.argtypes = [guid, guid, pointer]
    create.restype = ctypes.HRESULT
    create(ctypes.byref(_guid(_CLSID_META_HOST)), ctypes.byref(_guid(_IID_META_HOST)), ctypes.byref(meta_host))
    runtime_info = ctypes.c_void_p()
    # ICLRMetaHost::GetRuntime
    _method(meta_host, 3, ctypes.c_wchar_p, guid, pointer)(
        FRAMEWORK, ctypes.byref(_guid(_IID_RUNTIME_INFO)), ctypes.byref(runtime_info)
    )
    host = ctypes.c_void_p()
    # ICLRRuntimeInfo::GetInterface
    _method(runtime_info, 9, guid, guid, pointer)(
        ctypes.byref(_guid(_CLSID_RUNTIME_HOST)), ctypes.byref(_guid(_IID_RUNTIME_HOST)), ctypes.byref(host)
    )
    # ICLRRuntimeHost::Start; S_FALSE when the CLR already runs in this process.
    _method(host, 3)()
    return host


class NetFxHost(Runtime):
    """clr-loader runtime for the default AppDomain, which honours the executable's ``.exe.config``."""

    def __init__(self, bridge: Path) -> None:
        if not bridge.is_file():
            raise FileNotFoundError(bridge)
        self._bridge = bridge
        self._host = _start_runtime_host()
        # ICLRRuntimeHost::ExecuteInDefaultAppDomain
        self._execute = _method(
            self._host,
            11,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_uint32),
        )

    def info(self) -> RuntimeInfo:
        return RuntimeInfo(
            kind=".NET Framework (native host)",
            version=FRAMEWORK,
            initialized=True,
            shutdown=False,
            properties={"bridge": str(self._bridge)},
        )

    def _get_callable(self, assembly_path: StrOrPath, typename: str, function: str) -> Callable[[Any, int], Any]:
        from clr_loader.ffi import ffi

        assembly = str(Path(assembly_path).resolve())

        def call(data: Any, size: int) -> int:
            address = int(ffi.cast("uintptr_t", data))
            request = "|".join((assembly, typename, function, str(address), str(size)))
            result = ctypes.c_uint32()
            self._execute(str(self._bridge), BRIDGE_TYPE, "Invoke", request, ctypes.byref(result))
            return ctypes.c_int32(result.value).value

        return call

    def shutdown(self) -> None:
        # The .NET Framework cannot be restarted in a process; it ends with the process.
        pass


def install(bridge: Path) -> None:
    """Make the next ``import clr`` use this host instead of clr-loader's netfx loader."""
    import pythonnet  # type: ignore[import-untyped]

    pythonnet.set_runtime(NetFxHost(bridge))


def framework_compiler() -> Path:
    """The C# compiler shipped with the .NET Framework 4.x (AnyCPU IL, runs on x64 and ARM64)."""
    root = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "Microsoft.NET"
    for folder in ("FrameworkArm64", "Framework64", "Framework"):
        compiler = root / folder / FRAMEWORK / "csc.exe"
        if compiler.is_file():
            return compiler
    raise FileNotFoundError(f"csc.exe of .NET Framework {FRAMEWORK} not found under {root}")


def compile_bridge(output: Path) -> Path:
    source = Path(__file__).resolve().parents[2] / "netfx" / "NetFxBridge.cs"
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(  # noqa: S603
        [
            str(framework_compiler()),
            "/nologo",
            "/target:library",
            "/platform:anycpu",
            "/optimize+",
            f"/out:{output}",
            str(source),
        ],
        check=True,
    )
    return output


if __name__ == "__main__":
    print(compile_bridge(Path(sys.argv[1])))
