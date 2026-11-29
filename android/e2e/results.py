"""Every on-device test's result, from the JUnit XML the Android build writes, printed one per
line; fails if any test was skipped, failed or erred, or fewer than MIN ran. A test that skips
because the server's details never reached the device would otherwise look like a pass."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MIN = 5


def main(folder: str) -> int:
    ran, bad = 0, []
    for f in sorted(Path(folder).rglob("*.xml")):
        for case in ET.parse(f).getroot().iter("testcase"):
            name = f"{case.get('classname', '')}.{case.get('name', '')}"
            state = next((c.tag for c in case if c.tag in ("failure", "error", "skipped")),
                         "passed")
            print(f"{state:8} {name}")
            ran += 1
            if state != "passed":
                bad.append(name)
    print(f"{ran} test(s), {ran - len(bad)} passed")
    if bad or ran < MIN:
        print(f"NOT PROVEN: {len(bad)} not passed, {ran} ran (at least {MIN} must pass)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
