#!/usr/bin/env python3
"""Refresh installed Luna OS visuals without regenerating the boot menu."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import tempfile

REPO = Path(__file__).resolve().parents[1]


def helper(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brand = helper("install-ghost-brand")
grub = helper("ghost-grub-theme")
MENUS = ("boot/grub/ghostos-text.cfg", "boot/grub/ghostos-visitor.cfg", "boot/grub/grub.cfg")
ART = "boot/grub/ghostos-visitor/"
BANNERS = ("etc/issue", "etc/issue.net", "etc/motd")
LABEL = re.compile(rb"""^([ \t]*(?:menuentry|submenu)[ \t]+)(['"])([^'"\r\n]+)\2""", re.M)
OLD_TITLE = re.compile(rb"^(Advanced options for )?Ghost ?OS(?= Linux(?:,|$)|$)", re.I)


def relabel(data):
    """Only edit literal titles. Keep IDs, kernel arguments, and shell code intact."""
    if re.search(rb"(?m)^[ \t]*set[ \t]+default=.*ghost ?os", data, re.I):
        raise ValueError("Review the title-based default before renaming")
    def replace(match):
        if b"$" in match[3] or b"`" in match[3]:
            raise ValueError("Dynamic menu title")
        title = OLD_TITLE.sub(rb"\1Luna OS", match[3])
        return match[1] + match[2] + title + match[2]

    new = LABEL.sub(replace, data)
    titles = [m[3] for m in LABEL.finditer(new)]
    if not any(t.startswith(b"Luna OS Linux") for t in titles):
        raise ValueError("No recognized Luna OS Linux entry")
    if any(re.search(rb"ghost ?os", t, re.I) for t in titles):
        raise ValueError("Unexpected legacy title; inspect manually")
    if len(titles) != len(re.findall(rb"(?m)^[ \t]*(?:menuentry|submenu)[ \t]", data)):
        raise ValueError("Non-literal or complex menu title")
    return new


def read(root, name):
    path = root / name
    brand.safe_directory(root, path.parent)
    info = brand.check_file(path)
    return path.read_bytes(), stat.S_IMODE(info.st_mode), info.st_gid


def plan(root, repo):
    """Return target bytes; never read kernels or execute GRUB configuration."""
    if read(root, "etc/ghostos-install-state")[0].strip() != b"installed":
        raise ValueError("Not an installed Luna OS system")
    if (root / "run/archiso/bootmnt").exists():
        raise ValueError("Live sessions are not supported")
    menus = {name: read(root, name)[0] for name in MENUS}
    text, preview, active = menus.values()
    marker = grub.MARKER.encode()
    theme = b'set theme="$prefix/ghostos-visitor/theme.txt"'
    if marker in text or b"terminal_output console" not in text:
        raise ValueError("Expected an independent plain-text fallback")
    for data in (preview, active):
        if (marker not in data or theme not in data or
                b'configfile "$prefix/ghostos-text.cfg"' not in data):
            raise ValueError("Unrecognized managed GRUB layout")
    assets = grub.assets(repo)
    # Older installations only load the 16 and 20 pixel fonts. Do not edit
    # the loader or introduce an unguarded font dependency on these systems.
    if any(b"ghostos-32.pf2" not in data for data in (preview, active)):
        assets["theme.txt"] = assets["theme.txt"].replace(
            b"GhostOS Regular 32", b"GhostOS Regular 20")
    targets = {ART + name: data for name, data in assets.items()}
    prefixes = ("usr/share/grub/themes/obsidian/", "usr/share/plymouth/themes/ghostos/",
                "usr/share/sddm/themes/ghostos/")
    for name, src in brand.files(repo).items():
        if name.startswith(prefixes):
            data = src.read_bytes()
            if not data:
                raise ValueError("Empty theme asset: " + name)
            targets[name] = data
    # Preserve session identifiers and commands. Only update the known
    # descriptive string on installations that predate the Luna theme.
    session = "usr/share/wayland-sessions/ghostos.desktop"
    if (root / session).exists():
        data = read(root, session)[0]
        if b"Name=Luna OS (Hyprland)" in data.splitlines():
            targets[session] = data.replace(b"Comment=Luna OS Obsidian desktop\n",
                                            b"Comment=Luna OS Hyprland desktop\n")
    for name in BANNERS:
        data = read(root, name)[0]
        updated = data.replace(b"G H O S T O S", b"L U N A  O S")
        updated = updated.replace(b"GhostOS", b"Luna OS")
        updated = updated.replace(b"Obsidian Edition", b"Faithful Witness | John 1:5")
        if name == "etc/motd" and b"John 1:5" not in updated:
            updated = updated.rstrip() + b"\n  Faithful Witness | John 1:5\n"
        targets[name] = updated
    # Install the active menu last, after its assets and both fallbacks.
    targets.update({name: relabel(data) for name, data in menus.items()})
    return targets


def snapshot(root, targets):
    original = {}
    for name in targets:
        try:
            original[name] = read(root, name)
        except FileNotFoundError:
            brand.safe_directory(root, (root / name).parent)
            original[name] = None
    return original


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(root, targets):
    with tempfile.TemporaryDirectory(prefix="luna-brand-check-") as directory:
        candidate = Path(directory) / "menu.cfg"
        for name in MENUS:
            grub.check(root / name)
            candidate.write_bytes(targets[name])
            grub.check(candidate)


def backup(root, original, changes):
    folder = Path(tempfile.mkdtemp(prefix="luna-visual-", dir=root / "var/backups"))
    manifest = {}
    for name, data in changes.items():
        old = original[name]
        saved = folder / name
        manifest[name] = {"before": None, "after": digest(data)}
        if old is not None:
            saved.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            brand.write_file(saved, old[0], old[1], old[2])
            if saved.read_bytes() != old[0]:
                raise ValueError("Backup mismatch: " + name)
            manifest[name]["before"] = digest(old[0])
    brand.write_file(folder / "manifest.json", json.dumps(manifest, indent=2).encode(), 0o600, os.getegid())
    print("Verified backup:", folder, flush=True)
    return folder


def apply(root, repo, writer=brand.write_file, dry_run=False):
    base = root / "var/backups"
    brand.safe_directory(root, base)
    lock = base / ".ghost-brand.lock"
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        brand.check_file(lock)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        targets = plan(root, repo)
        original = snapshot(root, targets)
        validate(root, targets)
        changes = {name: data for name, data in targets.items()
                   if original[name] is None or original[name][0] != data}
        print(f"Validated all three GRUB menus; {len(changes)} visual files differ.", flush=True)
        if not changes or dry_run:
            return None
        folder = backup(root, original, changes)
        if snapshot(root, targets) != original:
            raise ValueError("Files changed since the backup; refusing to proceed")
        touched = []
        try:
            for name, data in changes.items():
                old = original[name]
                touched.append(name)
                writer(root / name, data, old[1] if old else 0o644, old[2] if old else os.getegid())
            for name, data in targets.items():
                if read(root, name)[0] != data:
                    raise ValueError("Read-back mismatch: " + name)
            for name in MENUS:
                grub.check(root / name)
            print("Verified all installed visuals, including active, preview and text menus.", flush=True)
        except BaseException:
            handlers = {sig: signal.signal(sig, signal.SIG_IGN) for sig in (signal.SIGTERM, signal.SIGINT)}
            try:
                brand.restore_changed(root, touched, original)
                if snapshot(root, targets) != original:
                    raise RuntimeError("Manual recovery needed from " + str(folder))
                print("Verified rollback; original files restored.", flush=True)
            finally:
                for sig, handler in handlers.items():
                    signal.signal(sig, handler)
            raise
        return folder
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up, apply and verify visual changes")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Administrator access is required to read installed GRUB menus")
    signal.signal(signal.SIGTERM, brand.interrupted)
    try:
        apply(Path("/"), REPO, dry_run=not args.apply)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, "Visual update stopped: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
