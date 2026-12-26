"""Show the failed tests on the page of a GitHub run: python tools/ci_failures.py <junit file>"""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

if Path(sys.argv[1]).is_file():
    for case in ET.parse(sys.argv[1]).iter("testcase"):
        for problem in [*case.findall("failure"), *case.findall("error")]:
            text = f"{case.get('classname')}::{case.get('name')}\n{(problem.text or '')[-1500:]}"
            print("::error::" + text.replace("%", "%25").replace("\r", "").replace("\n", "%0A"))
