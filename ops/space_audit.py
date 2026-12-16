#!/usr/bin/env python3
"""Where the device space went: this project, its siblings, and write health.

Read-only except for a tiny probe file it writes and removes.
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.dirname(os.path.dirname(ROOT))  # .../Documents


def du(path, limit=None):
    total = 0
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules")]
        for f in filenames:
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:8.2f} {unit}"
        n /= 1024
    return f"{n:.2f} GB"


print("== volumes ==")
for label, p in (("project", ROOT), ("Documents", DOCS), ("tmp", "/tmp"), ("/", "/")):
    try:
        st = os.statvfs(p)
        free = st.f_bavail * st.f_frsize
        total = st.f_blocks * st.f_frsize
        print(f"{label:10s} {p}\n           total {human(total)}  free {human(free)}")
    except Exception as e:  # noqa: BLE001
        print(f"{label:10s} {p}  -> {e}")

print("\n== sibling projects ==")
try:
    entries = []
    for name in os.listdir(DOCS):
        p = os.path.join(DOCS, name)
        if os.path.isdir(p):
            entries.append((du(p), p))
    for size, p in sorted(entries, reverse=True)[:15]:
        print(f"{human(size)}  {os.path.basename(p)}")
except Exception as e:  # noqa: BLE001
    print("  ->", e)

print("\n== project, biggest files ==")
files = []
for dirpath, dirnames, filenames in os.walk(ROOT):
    dirnames[:] = [d for d in dirnames if d not in (".git",)]
    for f in filenames:
        p = os.path.join(dirpath, f)
        try:
            files.append((os.path.getsize(p), os.path.relpath(p, ROOT)))
        except OSError:
            pass
print("git objects:", human(du(os.path.join(ROOT, ".git")) if os.path.isdir(os.path.join(ROOT, ".git")) else 0))
for size, p in sorted(files, reverse=True)[:15]:
    print(f"{human(size)}  {p}")

print("\n== write probe ==")
probe = os.path.join(ROOT, "ops", ".space_probe.txt")
try:
    with open(probe, "w") as fh:
        fh.write("ok\n")
    os.remove(probe)
    print("project write: OK")
except Exception as e:  # noqa: BLE001
    print("project write: FAILED ->", e)
try:
    import tempfile
    with tempfile.NamedTemporaryFile("w", delete=True) as fh:
        fh.write("ok")
    print("temp write: OK")
except Exception as e:  # noqa: BLE001
    print("temp write: FAILED ->", e)
print("\nshutil.disk_usage:", shutil.disk_usage(ROOT))
