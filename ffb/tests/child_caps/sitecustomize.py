"""Python runs this at the start of a process a test starts (scffb_testlib.at_caps puts this folder on
PYTHONPATH): the process gets the caps its test runs at, SCFFB_TEST_CAPS, "<cap>,<the spring's cap>"."""
import os
import sys
from pathlib import Path

if os.environ.get("SCFFB_TEST_CAPS"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import scffb_testlib

    scffb_testlib.at_caps(*map(float, os.environ["SCFFB_TEST_CAPS"].split(",")))
