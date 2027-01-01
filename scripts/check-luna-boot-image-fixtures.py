#!/usr/bin/env python3
"""Exercise boot image checks without privileges or access to the installed system."""
from pathlib import Path
import runpy

m = runpy.run_path(str(Path(__file__).with_name("check-luna-boot-image.py")))
version = "1.2.3"
files = {"init", "hooks/plymouth", "usr/bin/plymouthd", "usr/lib/modules/1.2.3/modules.dep.bin"}
original = files | {"kernel/x86/microcode/AuthenticAMD.bin", "usr/bin/cryptsetup"}
m["verify_contents"](original, original | {"new-theme"}, version)
m["validate_theme"]({"logo.png": "sha"}, {"logo.png": "sha"})
for name in original:
    try:
        m["verify_contents"](original, original - {name}, version)
    except ValueError:
        continue
    raise AssertionError("Allowed removal of " + name)
for current in ({}, {"logo.png": "wrong"}, {"logo.png": "sha", "logo-old.png": "old"}):
    try:
        m["validate_theme"](current, {"logo.png": "sha"})
    except ValueError:
        continue
    raise AssertionError("Accepted a mismatched Plymouth theme")
try:
    m["verify_contents"](files, files, "4.5.6")
except ValueError:
    pass
else:
    raise AssertionError("Accepted the wrong kernel module version")
print("PASS: preserved archives, correct modules and exact Plymouth assets")
