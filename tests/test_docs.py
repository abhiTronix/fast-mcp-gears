"""The tool and prompt reference on the docs site, and the README's
table of tool groups, match what the server sends.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

GENERATOR = Path(__file__).parents[1] / "docs" / "gen_tools.py"


@pytest.mark.skipif(sys.platform != "linux", reason="start_virtual_camera exists only on Linux")
def test_tool_reference_is_current():
    run = subprocess.run(
        [sys.executable, str(GENERATOR), "--check"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert run.returncode == 0, f"{run.stderr}\nRun: uv run python docs/gen_tools.py"
