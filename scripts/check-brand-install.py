#!/usr/bin/env python3
from pathlib import Path
import importlib.util
import tempfile
import signal
import os
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("brand",root/"scripts/install-ghost-brand.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory() as t:
    target=Path(t)
    p=target/"usr/share/pixmaps/ghostos.svg"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"old logo")
    # Upgrade an older install, not just a clean sandbox. Missing files must
    # be removed on failure; the old login and splash names must survive.
    metadata = ("usr/share/sddm/themes/ghostos/metadata.desktop",
                "usr/share/plymouth/themes/ghostos/ghostos.plymouth")
    fonts = [f"usr/share/grub/themes/obsidian/ghostos-{size}.pf2" for size in (16, 20, 32)]
    old = b"Name=Luna OS Phantom\n"
    for name in metadata:
        (target/name).parent.mkdir(parents=True)
        (target/name).write_bytes(old)

    def fail(path,data,mode,gid):
        if path.name=="logo.txt":
            raise OSError("injected failure")
        m.write_file(path,data,mode,gid)
    try:
        m.deploy(target,root,fail)
    except OSError:
        pass
    else:
        raise AssertionError("Expected injected error")
    assert p.read_bytes()==b"old logo"
    assert not (target/"usr/share/ghostos/branding/logo.txt").exists()
    previous=signal.signal(signal.SIGTERM,m.interrupted)
    def interrupt(path,data,mode,gid):
        m.write_file(path,data,mode,gid)
        if path.name=="logo.txt":
            os.kill(os.getpid(),signal.SIGTERM)
    try:
        m.deploy(target,root,interrupt)
    except InterruptedError:
        pass
    else:
        raise AssertionError("Expected signal interruption")
    finally:
        signal.signal(signal.SIGTERM,previous)
    assert p.read_bytes()==b"old logo"
    assert not (target/"usr/share/ghostos/branding/logo.txt").exists()
    def fail_after_fonts(path,data,mode,gid):
        m.write_file(path,data,mode,gid)
        if path.name == "ghostos-32.pf2":
            raise OSError("injected boot theme update failure")
    try:
        m.deploy(target,root,fail_after_fonts)
    except OSError:
        pass
    else:
        raise AssertionError("Expected boot theme update failure")
    assert all((target/name).read_bytes() == old for name in metadata)
    assert all(not (target/name).exists() for name in fonts)
    backup=m.deploy(target,root)
    assert (backup/"usr/share/pixmaps/ghostos.svg").read_bytes()==b"old logo"
    for name in metadata:
        assert (backup/name).read_bytes() == old
        assert b"Name=Luna OS Faithful Witness" in (target/name).read_bytes()
    for name in fonts:
        assert (target/name).read_bytes() == (root/"branding/grub/obsidian"/Path(name).name).read_bytes()
    for name,src in m.files(root).items():
        assert (target/name).read_bytes()==src.read_bytes()
    p.unlink()
    p.symlink_to(target/"var/backups")
    try:
        m.deploy(target,root)
    except ValueError:
        pass
    else:
        raise AssertionError("Symlink accepted")
print("Brand installation fixtures passed: byte checks, backup, rollback and symlink refusal.")
