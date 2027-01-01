#!/usr/bin/env python3
"""Isolated shell supervisor test; no access to the running desktop."""
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    base=Path(temp);runtime=base/"runtime";runtime.mkdir(mode=0o700)
    config=base/"config";(config/"ghostos").mkdir(parents=True)
    for name in ("native-shell.py","design.py"):
        (config/"ghostos"/name).write_text("# fixture\n")
    (config/"ghostos/session-process.sh").write_bytes((ROOT/"config/ghostos/session-process.sh").read_bytes())
    scripts=base/"bin";scripts.mkdir()
    tool=base/"ghost-shell"
    tool.write_text((ROOT/"tools/ghost-shell").read_text().replace('[[ -f /etc/ghostos-release ]]','true',1))
    tool.chmod(0o755)
    def fake(name,body):
        p=scripts/name;p.write_text(body);p.chmod(0o755)
    fake("pgrep","#!/bin/sh\nexit 1\n")
    fake("dunst","#!/bin/sh\nexit 0\n")
    fake("waybar", "#!"+sys.executable+"""
import json, os, sys, time
from pathlib import Path
events = Path(os.environ["EVENTS"])
if sys.argv[1:]:
    assert sys.argv[1::2] == ["-c", "-s"]
    config, css = map(Path, sys.argv[2::2])
    assert config.parent == css.parent and config.parent.parent == Path(os.environ["XDG_RUNTIME_DIR"])
    assert config.parent.stat().st_mode & 0o077 == 0
    bar = json.loads(config.read_text())
    assert bar["layer"] == "top" and bar["exclusive"] and bar["modules-center"] == ["clock"]
    assert bar["custom/luna"]["format"].startswith("Luna OS")
    assert "exec" not in config.read_text() and "background-color: #101923" in css.read_text()
    event = "rescue"
elif (events.parent/"failed-config").exists():
    with events.open("a") as f: f.write("failed\\n")
    sys.exit(1)
else:
    event = "waybar"
with events.open("a") as f: f.write(event + "\\n")
while True: time.sleep(.1)
""")
    fake("python","#!/bin/sh\nif [ \"$1\" = -c ]; then exit 0; fi\nprintf 'native\\n' >> \"$EVENTS\"\nexit 7\n")
    events=base/"events";events.touch()
    env=dict(os.environ,PATH=str(scripts)+":"+os.environ["PATH"],XDG_RUNTIME_DIR=str(runtime),
             XDG_CONFIG_HOME=str(config),XDG_STATE_HOME=str(base/"state"),WAYLAND_DISPLAY="fixture",EVENTS=str(events))
    def wait_for(fn):
        end=time.monotonic()+8
        while time.monotonic()<end:
            if fn():return
            time.sleep(.05)
        raise AssertionError(events.read_text())
    def call(*args):return subprocess.run([str(tool),*args],env=env,check=True,capture_output=True,text=True)
    proc=subprocess.Popen([str(tool),"start"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        wait_for(lambda:events.read_text().count("waybar")==1)
        call("start")
        assert events.read_text().count("waybar")==1
        call("restart")
        wait_for(lambda:events.read_text().count("waybar")==2)
        call("persist-native")
        wait_for(lambda:"native" in events.read_text() and events.read_text().count("waybar")==3)
        assert "Saved mode: classic" in call("status").stdout
        assert (config/"ghostos/safe-mode").exists()
        assert (config/"ghostos/shell-mode").read_text().strip()=="classic"
        call("fallback")
        wait_for(lambda:events.read_text().count("waybar")==4)
        user_bar = config/"waybar"
        user_bar.mkdir()
        (user_bar/"config.jsonc").write_text("broken input\n")
        (user_bar/"style.css").write_text("custom style\n")
        before = {p.name:p.read_bytes() for p in user_bar.iterdir()}
        broken = base/"failed-config"
        broken.touch()
        call("restart")
        wait_for(lambda:events.read_text().count("rescue")==1)
        assert events.read_text().splitlines()[-3:] == ["failed", "failed", "rescue"]
        assert {p.name:p.read_bytes() for p in user_bar.iterdir()} == before
        assert (config/"ghostos/shell-mode").read_text().strip()=="classic"
        call("start")
        assert events.read_text().count("rescue")==1
        broken.unlink()
        call("normal")
        wait_for(lambda:events.read_text().count("waybar")==5)
        call("rescue")
        wait_for(lambda:events.read_text().count("rescue")==2)
        assert "Requested session mode: rescue" in call("status").stdout
        call("normal")
        wait_for(lambda:events.read_text().count("waybar")==6)
        assert {p.name:p.read_bytes() for p in user_bar.iterdir()} == before
    finally:
        proc.terminate()
        try:proc.wait(timeout=5)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()
    assert not list(runtime.glob("ghost-shell-*.pid"))
    assert not list(runtime.glob("ghost-shell-*.rescue.*"))
print("Shell singleton, restart, native fallback, Waybar auto/manual recovery, config preservation and cleanup passed.")
