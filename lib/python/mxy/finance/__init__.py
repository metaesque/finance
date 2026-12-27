"""Zero-shim PEP 562 lazy class export binder for mxy.finance."""

import pathlib
import pkgutil
import sys

__path__ = pkgutil.extend_path(__path__, __name__)

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # PackageExports

__all__, __getattr__, __dir__ = workspace.PackageExports.bindPackage(
    __name__, __path__, globals()
)
