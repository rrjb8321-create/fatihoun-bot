# bot-03-screenshot.py
# بيصوّر شاشة كل نسخة من المحاكي ويحفظ الصور في مجلد screens
# لازم تشغّل bot-02-connect.py الأول
# شغّله بـ:  python bot-03-screenshot.py

import subprocess
import json
import os
import sys

ADB_PATH = r"C:\platform-tools\adb.exe"  # عدّله لو adb في مكان تاني
OUT_DIR = "screens"

if not os.path.exists("instances.json"):
    print("مفيش ملف instances.json - شغّل bot-02-connect.py الأول")
    sys.exit(1)

with open("instances.json", encoding="utf-8") as f:
    instances = json.load(f)

os.makedirs(OUT_DIR, exist_ok=True)

ok = 0
for i, inst in enumerate(instances, start=1):
    addr = inst["addr"]
    path = os.path.join(OUT_DIR, f"instance-{i:02d}-{addr.split(':')[1]}.png")
    try:
        r = subprocess.run(
            [ADB_PATH, "-s", addr, "exec-out", "screencap", "-p"],
            capture_output=True, timeout=30,
        )
    except Exception as e:
        print(f"[!] {addr}: مشكلة - {e}")
        continue
    if r.returncode == 0 and r.stdout[:4] == b"\x89PNG":
        with open(path, "wb") as f:
            f.write(r.stdout)
        print(f"[+] {path}")
        ok += 1
    else:
        print(f"[!] {addr}: الصورة طلعت فاضية")

print("=" * 40)
print(f"خلصت: {ok} صورة في مجلد screens")
print("ابعتلي الصور اللي فيها شاشة المهام اليومية في اللعبة عشان أبني البوت على أساسها")
