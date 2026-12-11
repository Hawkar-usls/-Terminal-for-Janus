#!/usr/bin/env python3
"""Stable operator-owned console; reload the observer only after validated update."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RELOAD = 75

def main():
    args = sys.argv[1:]
    if "--once" in args or "--run" in args:
        print("Supervisor requires continuous observation; use janus_live_observer.py for one-shot commands.")
        return 2
    env = dict(os.environ, PYTHONUTF8="1", JANUS_LIVE_SUPERVISED="1")
    while True:
        try:
            result = subprocess.run([sys.executable, "-u", str(ROOT / "tools/janus_live_observer.py"),
                                     "--auto-update", *args], cwd=ROOT, env=env)
        except KeyboardInterrupt:
            return 0
        if result.returncode != RELOAD:
            return result.returncode
        print("JANUS LIVE | observer reloading automatically in this same console", flush=True)

if __name__ == "__main__":
    sys.exit(main())
