"""Provide the documented Robot Framework version as `extra.robot_version`.

The print page cover shows it. A release deployed with mike names it
(`MIKE_DOCS_VERSION`, such as `7.5.1`); otherwise, as for `dev`, it is read from
`src/robot/version.py` as text, because importing `robot` here would import the
source tree only for this.
"""

import os
import re
from pathlib import Path

_VERSION_FILE = Path(__file__).parents[3] / "src/robot/version.py"


def on_config(config):
    deployed = os.environ.get("MIKE_DOCS_VERSION", "")
    if re.fullmatch(r"\d+(\.\d+)*", deployed):
        config.extra["robot_version"] = deployed
        return config
    match = re.search(r'^VERSION = "([^"]+)"', _VERSION_FILE.read_text(), re.M)
    if not match:
        raise ValueError(f"No VERSION in {_VERSION_FILE}")
    config.extra["robot_version"] = match.group(1)
    return config
