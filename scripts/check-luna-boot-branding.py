#!/usr/bin/env python3
"""Check visible boot branding without running installers or touching the host."""
import configparser
from pathlib import Path
import re

import yaml

root = Path(__file__).resolve().parents[1]
profile = root / "iso/ghostos"
overlay = profile / "airootfs"
installer = root / "installer/calamares"


def mirrored(source, target):
    assert source.read_bytes() == target.read_bytes(), f"Overlay drift: {target}"
    return source.read_text()


def ini(path, section):
    config = configparser.ConfigParser(interpolation=None)
    config.read(path)
    return config[section]


branding = "branding/ghostos/branding.desc"
brand = yaml.safe_load(mirrored(installer / branding, overlay / "etc/calamares" / branding))
assert brand["strings"]["bootloaderEntryName"] == "Luna OS"
loader = "modules/bootloader.conf"
boot = yaml.safe_load(mirrored(installer / loader, overlay / "etc/calamares" / loader))
assert boot["efiBootLoader"] == "grub" and boot["efiBootloaderId"] == "LunaOS"
assert boot["installEFIFallback"] is True
finalizer = mirrored(root / "tools/ghost-install-finalize", overlay / "usr/local/lib/ghostos/install-finalize")
assert re.findall(r"^GRUB_DISTRIBUTOR=(.*)$", finalizer, re.M) == ['"Luna OS"']
assert 'GRUB_TOP_LEVEL="/boot/vmlinuz-linux"' in finalizer
assert 'GRUB_THEME="/usr/share/grub/themes/obsidian/theme.txt"' in finalizer

for path in ("grub/grub.cfg", "grub/loopback.cfg"):
    text = (profile / path).read_text()
    assert "default=ghostos" in text
    entries = re.findall(r'^menuentry "([^"]+)" .*--id \'([^\']+)\' \{', text, re.M)
    assert entries == [
        ("Luna OS Live", "ghostos"),
        ("Luna OS - Kernel candidate", "ghostkernel"),
        ("Luna OS - Text recovery", "ghostos-recovery"),
        ("Luna OS - Accessibility mode", "ghostos-accessibility"),
    ], path
    assert "vmlinuz-linux-ghostos" in text and "initramfs-linux-ghostos.img" in text

bios = (profile / "syslinux/archiso_sys-linux.cfg").read_text()
labels = re.findall(r"^MENU LABEL (.+)$", bios, re.M)
assert labels == ["Luna OS Live", "Luna OS - Kernel candidate",
                  "Luna OS - Accessibility mode", "Luna OS - Text recovery"]
assert re.findall(r"^LABEL (.+)$", bios, re.M) == ["arch", "ghostkernel", "archspeech", "ghostos-recovery"]
assert "MENU TITLE Luna OS | John 1:5" in (profile / "syslinux/archiso_head.cfg").read_text()
for name in ("01-archiso-linux", "02-archiso-speech-linux", "03-ghostkernel"):
    path = profile / "efiboot/loader/entries" / (name + ".conf")
    assert path.read_text().startswith("title    Luna OS"), path

theme = root / "branding/grub/obsidian/theme.txt"
grub_theme = mirrored(theme, profile / "grub/themes/obsidian/theme.txt")
assert 'text = "LUNA OS"' in grub_theme and "John 1:5" in grub_theme
mirrored(theme, overlay / "usr/share/grub/themes/obsidian/theme.txt")
for name, metadata, section in (("sddm", "metadata.desktop", "SddmGreeterTheme"),
                                ("plymouth", "ghostos.plymouth", "Plymouth Theme")):
    path = root / "branding" / name / "ghostos" / metadata
    mirrored(path, overlay / "usr/share" / name / "themes/ghostos" / metadata)
    meta = ini(path, section)
    assert meta["Name"] == "Luna OS Faithful Witness"
    if name == "sddm":
        assert meta["Theme-Id"] == "ghostos" and meta["MainScript"] == "Main.qml"
    else:
        assert meta["ModuleName"] == "script"
        assert ini(path, "script")["ScriptFile"] == "/usr/share/plymouth/themes/ghostos/ghostos.script"
assert ini(overlay / "usr/share/wayland-sessions/ghostos.desktop", "Desktop Entry")["Name"].startswith("Luna OS")
release = mirrored(overlay / "etc/os-release", overlay / "etc/ghostos-release")
assert 'NAME="Luna OS"' in release.splitlines() and "ID=ghostos" in release.splitlines()
for banner in ("issue", "issue.net", "motd"):
    text = (overlay / "etc" / banner).read_text()
    assert "LUNA OS" in " ".join(text.replace("L U N A  O S", "LUNA OS").split())
    assert "John 1:5" in text and "G H O S T" not in text
print("Luna OS boot, console and login labels and legacy boot identifiers verified (source only).")
