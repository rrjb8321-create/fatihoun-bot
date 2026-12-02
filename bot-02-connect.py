# bot-02-connect.py
# بيكتشف نسخ المحاكي MuMuPlayer وبيتصل بيها كلها عن طريق ADB
# شغّله بـ:  python bot-02-connect.py

import subprocess
import json
import sys

ADB_PATH = r"C:\platform-tools\adb.exe"  # عدّله لو adb في مكان تاني

# MuMuPlayer 12 بيستخدم البورتات 16384 + 32 * رقم النسخة
# (نسخة 0 = 16384، نسخة 1 = 16416، نسخة 2 = 16448 ... إلخ)
# وبنجرب كمان نظام MuMu القديم 7555 + 2 * رقم النسخة احتياطي
PORTS = [16384 + 32 * i for i in range(64)] + [7555 + 2 * i for i in range(64)]

def run(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        out = r.stdout.decode("utf-8", errors="replace")
        err = r.stderr.decode("utf-8", errors="replace")
        return out + err
    except Exception as e:
        return str(e)

found = []
print("بدور على النسخ... استنى شوية")

# إعادة تشغيل سيرفر ADB الأول عشان ينضف
run([ADB_PATH, "start-server"])

for port in PORTS:
    addr = f"127.0.0.1:{port}"
    out = run([ADB_PATH, "connect", addr])
    if "connected to" not in out:
        continue
    # تأكيد إن الجهاز شغال فعلاً مش مجرد اتصال وهمي
    state = run([ADB_PATH, "-s", addr, "get-state"])
    if "device" not in state:
        run([ADB_PATH, "disconnect", addr])
        continue
    # نجيب اسم الجهاز
    model = run([ADB_PATH, "-s", addr, "shell", "getprop", "ro.product.model"]).strip()
    found.append({"addr": addr, "port": port, "model": model})
    print(f"[+] نسخة لقيتها على {addr} ({model})")

if not found:
    print("ملقيتش أي نسخة!")
    print("لو المحاكي شغال وفيه نسخ مفتوحة: افتح إعدادات MuMu وتأكد إن ADB متفعّل")
    sys.exit(1)

with open("instances.json", "w", encoding="utf-8") as f:
    json.dump(found, f, ensure_ascii=False, indent=2)

print("=" * 40)
print(f"تمام، لقيت {len(found)} نسخة وحفظتهم في ملف instances.json")
print("دلوقتي شغّل:  python bot-03-screenshot.py")
