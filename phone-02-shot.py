# phone-02-shot.py
# تجربة: بيصور شاشة الموبايل ويحفظ الصورة في screen.png
# شغّله بـ:  python phone-02-shot.py

import subprocess

ADB = "adb"

r = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)

if r.returncode == 0 and r.stdout[:4] == b"\x89PNG":
    with open("screen.png", "wb") as f:
        f.write(r.stdout)
    print("تمام! الصورة اتحفظت في screen.png")
    print("نفّذ الأمر ده عشان تنسخها للداونلود وتبعتهالي:")
    print("cp screen.png ~/storage/downloads/")
else:
    print("فيه مشكلة:")
    print(r.stderr.decode("utf-8", errors="replace"))
    print("لو مكتوب offline أو no devices: أعد خطوة adb connect من ملف التجهيز")
