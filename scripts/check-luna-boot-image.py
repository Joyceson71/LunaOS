#!/usr/bin/env python3
"""Audit or refresh just the normal Arch initramfs with a tested Plymouth theme.

Never writes a kernel, fallback image, EFI file or GRUB configuration. The
default operation is a read-only comparison. Run as root on the installed host.
"""
import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess
import tempfile

THEME = Path("usr/share/plymouth/themes/ghostos")
IMAGE = Path("/boot/initramfs-linux.img")
FALLBACK = IMAGE.with_name("initramfs-linux-fallback.img")
KERNEL = IMAGE.with_name("vmlinuz-linux")
BACKUPS = Path("/var/backups")
MARKER = b"Pre-mount break requested"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    return {p.name: digest(p) for p in (root / THEME).iterdir() if p.is_file()}


def inspect(image):
    with tempfile.TemporaryDirectory(prefix="luna-splash-") as tmp:
        subprocess.run(["/usr/bin/lsinitcpio", "--cpio", "-x", image],
                       cwd=tmp, check=True, stdout=subprocess.DEVNULL)
        root = Path(tmp)
        config = (root / "etc/plymouth/plymouthd.conf").read_text()
        require("Theme=ghostos" in config.splitlines(), "Not the managed Plymouth theme")
        settings = (root / THEME / "ghostos.plymouth").read_text()
        name = next(line for line in settings.splitlines() if line.startswith("Name="))
        print(image.name, name, flush=True)
        return inventory(root)


def members(image):
    result = subprocess.check_output(["/usr/bin/lsinitcpio", "-l", image], text=True)
    return {line.strip().removeprefix("./").lstrip("/") for line in result.splitlines()}


def verify_contents(old, new, version):
    missing = old - new
    require(not missing, "Missing archive entries: " + repr(sorted(missing)[:10]))
    for name in ("init", "hooks/plymouth", "usr/bin/plymouthd",
                 "usr/lib/modules/" + version + "/modules.dep.bin"):
        require(name in new, "Missing required boot file: " + name)


def validate_theme(actual, expected):
    require(actual == expected, "The candidate does not contain the installed artwork")


def flush_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def boot_test(image):
    # Pass the root-only archive to a dedicated unprivileged VM via a private
    # memory file, rather than changing permissions on /boot or a backup.
    user = pwd.getpwnam("nobody")
    fd = os.memfd_create("luna-boot-test")
    try:
        with image.open("rb") as src, os.fdopen(os.dup(fd), "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.fchown(fd, user.pw_uid, user.pw_gid)
        os.fchmod(fd, 0o400)
        cmd = ["/usr/bin/qemu-system-x86_64", "-machine", "q35,accel=tcg",
               "-m", "1024", "-nodefaults", "-display", "none", "-nic", "none",
               "-vga", "std", "-monitor", "none", "-serial", "stdio", "-no-reboot",
               "-kernel", str(KERNEL), "-initrd", f"/proc/self/fd/{fd}",
               "-append", "console=tty1 console=ttyS0 splash break=premount"]
        try:
            result = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                    cwd="/", env={"PATH": "/usr/bin", "HOME": "/"},
                                    user=user.pw_uid, group=user.pw_gid, extra_groups=(),
                                    pass_fds=(fd,), timeout=35)
            output = result.stdout + result.stderr
        except subprocess.TimeoutExpired as exc:
            output = (exc.stdout or b"") + (exc.stderr or b"")
        require(MARKER in output and b"Kernel panic" not in output,
                "Diskless boot test did not reach pre-mount: " + repr(output[-600:]))
        print("PASS: exact candidate reached pre-mount in a diskless VM", flush=True)
    finally:
        os.close(fd)

def rebuild(expected):
    require(os.geteuid() == 0, "Administrator access is required")
    require(Path("/etc/ghostos-install-state").read_text().strip() == "installed"
            and not Path("/run/archiso/bootmnt").exists(), "Not an installed Luna OS host")
    version = os.uname().release
    originals = (IMAGE, KERNEL, FALLBACK)
    for path in originals:
        st = path.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_nlink == 1
                and not st.st_mode & 0o022, "Unexpected boot file: " + str(path))
    before = {path: digest(path) for path in originals}
    require(before[KERNEL] == digest(Path("/usr/lib/modules") / version / "vmlinuz"),
            "The boot kernel does not match the running kernel modules")
    backup = Path(tempfile.mkdtemp(prefix="luna-initramfs-", dir=BACKUPS))
    saved = backup / IMAGE.name
    shutil.copyfile(IMAGE, saved)
    with saved.open("rb") as stream:
        os.fsync(stream.fileno())
    require(digest(saved) == before[IMAGE], "Backup checksum mismatch")
    flush_directory(backup)
    flush_directory(BACKUPS)
    print("Verified backup:", saved, before[IMAGE], flush=True)

    with tempfile.TemporaryDirectory(prefix=".luna-boot-", dir=IMAGE.parent) as tmp:
        staged = Path(tmp) / IMAGE.name
        subprocess.run(["/usr/bin/mkinitcpio", "--nopost", "-k", KERNEL, "-g", staged],
                       check=True, cwd="/", stdout=subprocess.DEVNULL)
        old, new = members(saved), members(staged)
        verify_contents(old, new, version)
        validate_theme(inspect(staged), expected)
        print(f"PASS: all {len(old)} original entries and {len(expected)} theme files", flush=True)
        tested = digest(staged)
        boot_test(staged)
        require(tested == digest(staged) and expected == inventory(Path("/")),
                "Candidate or installed theme changed during verification")
        require(all(digest(path) == before[path] for path in originals),
                "Installed boot files changed during verification")
        os.chown(staged, 0, IMAGE.stat().st_gid)
        os.chmod(staged, stat.S_IMODE(IMAGE.stat().st_mode))
        with staged.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(staged, IMAGE)
        try:
            flush_directory(IMAGE.parent)
            require(digest(IMAGE) == tested, "Installed image checksum mismatch")
        except BaseException:
            shutil.copyfile(saved, staged)
            os.chown(staged, 0, IMAGE.stat().st_gid)
            os.chmod(staged, stat.S_IMODE(IMAGE.stat().st_mode))
            require(digest(staged) == before[IMAGE], "Rollback copy mismatch")
            os.replace(staged, IMAGE)
            flush_directory(IMAGE.parent)
            raise
        print("Installed verified normal image:", tested, flush=True)
        print("Unchanged kernel and fallback:", before[KERNEL], before[FALLBACK], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fallback", action="store_true", help="Audit the fallback only")
    group.add_argument("--rebuild-normal", action="store_true", help="Back up, test and replace only the normal image")
    args = parser.parse_args()
    installed = inventory(Path("/"))
    image = FALLBACK if args.fallback else IMAGE
    embedded = inspect(image)
    diff = sorted(k for k in installed.keys() | embedded.keys() if embedded.get(k) != installed.get(k))
    print(f"Installed: {len(installed)}; embedded: {len(embedded)}; differences: {diff}", flush=True)
    if not diff or not args.rebuild_normal:
        return bool(diff)
    require("Name=Luna OS Faithful Witness" in (Path("/") / THEME / "ghostos.plymouth").read_text().splitlines(),
            "Install the verified Luna OS theme first")
    with IMAGE.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rebuild(installed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
