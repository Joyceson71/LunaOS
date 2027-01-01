#!/usr/bin/env python3
"""Exercise installed branding on a disposable filesystem only."""
import importlib.util
from pathlib import Path
import tempfile

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("luna", root / "scripts/luna-installed-branding.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

MENU = b"""set default=0
set timeout=3
terminal_output console
menuentry 'GhostOS Linux' --class ghostos --id 'ghostos-main' {
    linux /boot/vmlinuz-linux root=UUID=test quiet splash
    initrd /boot/initramfs-linux.img
}
submenu 'Advanced options for GhostOS Linux' --id 'ghostos-advanced' {
    menuentry 'GhostOS Linux, with Linux linux' --id 'ghostos-linux' {
        linux /boot/vmlinuz-linux root=UUID=test
    }
    menuentry 'GhostOS Linux, with Linux linux (recovery mode)' --id 'ghostos-recovery' {
        linux /boot/vmlinuz-linux root=UUID=test systemd.unit=multi-user.target
    }
}
menuentry 'UEFI Firmware Settings' --id 'uefi-firmware' { fwsetup; }
# GhostOS is a comment, not a label.
"""
assert m.relabel(MENU) == MENU.replace(b"GhostOS Linux", b"Luna OS Linux")
assert m.relabel(m.relabel(MENU)) == m.relabel(MENU)
for invalid in (b"set default='GhostOS Linux'\n", b"menuentry '$dynamic' { true; }\n",
                b"menuentry 'Unrecognized GhostOS entry' { true; }\n"):
    try:
        m.relabel(MENU + invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted unsafe menu")

for legacy in (True, False):
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp)
        def put(name, data):
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        put("etc/ghostos-install-state", b"installed\n")
        session = "usr/share/wayland-sessions/ghostos.desktop"
        old_session = (b"[Desktop Entry]\nName=Luna OS (Hyprland)\n"
                       b"Comment=Luna OS Obsidian desktop\nExec=/usr/local/bin/ghostos-session\n")
        put(session, old_session)

        put("etc/issue", b"  L U N A  O S\n  Obsidian Edition\n")
        put("etc/issue.net", b"  G H O S T O S\n  Obsidian Edition\n")
        put("etc/motd", b"Welcome to Luna OS 0.5.2-alpha\n")
        put("boot/vmlinuz-linux", b"kernel must not change")
        put("boot/initramfs-linux.img", b"initramfs must not change")
        (dest / "var/backups").mkdir(parents=True)
        for name in m.brand.files(root):
            if name.startswith(("usr/share/grub/", "usr/share/sddm/", "usr/share/plymouth/")):
                put(name, b"previous theme")
        put(m.ART + "theme.txt", b"old theme")
        _, preview, active = m.grub.variants(MENU)
        if legacy:
            preview, active = [data.replace(b"ghostos-32.pf2", b"ghostos-20.pf2")
                               for data in (preview, active)]
        for name, data in zip(m.MENUS, (MENU, preview, active)):
            put(name, data)
            (dest / name).chmod(0o600)
        targets = m.plan(dest, root)
        before = m.snapshot(dest, targets)
        assert m.apply(dest, root, dry_run=True) is None
        assert m.snapshot(dest, targets) == before

        def interrupt(path, data, mode, gid):
            m.brand.write_file(path, data, mode, gid)
            if path == dest / m.MENUS[-1]:
                raise OSError("Injected final menu write failure")

        try:
            m.apply(dest, root, interrupt)
        except OSError as exc:
            assert "Injected" in str(exc)
        else:
            raise AssertionError("Expected failure")
        assert m.snapshot(dest, targets) == before
        backup = m.apply(dest, root)
        assert (backup / session).read_bytes() == old_session
        assert (dest / session).read_bytes() == old_session.replace(b"Obsidian desktop", b"Hyprland desktop")
        assert (backup / m.MENUS[2]).read_bytes() == active
        assert (dest / m.MENUS[2]).read_bytes() == active.replace(b"GhostOS Linux", b"Luna OS Linux")
        assert (dest / m.MENUS[2]).stat().st_mode & 0o777 == 0o600
        assert b"0.5.2-alpha" in (dest / "etc/motd").read_bytes()
        assert b"G H O S T" not in (dest / "etc/issue.net").read_bytes()
        assert b"John 1:5" in (dest / "etc/issue.net").read_bytes()
        assert (dest / "boot/vmlinuz-linux").read_bytes() == b"kernel must not change"
        assert (dest / "boot/initramfs-linux.img").read_bytes() == b"initramfs must not change"
        theme = (dest / m.ART / "theme.txt").read_bytes()
        assert b"LUNA OS" in theme and (b"GhostOS Regular 32" not in theme) == legacy
        assert m.apply(dest, root) is None
        (dest / "etc/issue.net").unlink()
        (dest / "etc/issue.net").symlink_to(dest / "etc/issue")
        try:
            m.apply(dest, root)
        except ValueError:
            pass
        else:
            raise AssertionError("Accepted symlink")
print("Luna installed branding: labels, fallback, legacy fonts, backup, rollback and idempotence passed.")
