import subprocess
import sys
from pathlib import Path

import pytest

from learnontheroad_desktop import netfx_host

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason=".NET Framework host")

PROBE = """
import sys
from pathlib import Path
from learnontheroad_desktop import netfx_host
netfx_host.install(Path(sys.argv[1]))
import clr, pythonnet, webview.util
assert pythonnet.get_runtime_info().kind == ".NET Framework (native host)"
clr.AddReference("System.Windows.Forms")
clr.AddReference(webview.util.interop_dll_path("Microsoft.Web.WebView2.Core.dll"))
from System import Environment
from System.Windows.Forms import Form
from Microsoft.Web.WebView2.Core import CoreWebView2Environment
print(Environment.Version.Major, Environment.Is64BitProcess, Form.__name__, CoreWebView2Environment.__name__)
"""


def test_native_host_loads_pythonnet_winforms_and_webview2(tmp_path: Path) -> None:
    # Separate process: the CLR cannot be unloaded and pytest may already have clr-loader's host.
    bridge = netfx_host.compile_bridge(tmp_path / "LearnOnTheRoad.NetFxBridge.dll")
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", PROBE, str(bridge)], capture_output=True, text=True, timeout=120, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == ["4", "True", "Form", "CoreWebView2Environment"]


def test_missing_bridge_is_reported() -> None:
    with pytest.raises(FileNotFoundError):
        netfx_host.NetFxHost(Path("missing.dll"))
