# bot-04-tap.py
# قاعدة البوت: بيقارن صورة الشاشة بصور الأزرار المحفوظة في مجلد templates
# وبيدوس مكان الزرار لما يلاقيه
# ملف templates لسه فاضي: هنملاه من صور الشاشة اللي المستخدم هيبعتها
# شغّله بـ:  python bot-04-tap.py

import subprocess
import json
import os
import sys
import time

import cv2
import numpy as np

ADB_PATH = r"C:\platform-tools\adb.exe"  # عدّله لو adb في مكان تاني
TEMPLATES_DIR = "templates"  # هنا هنحط صور الأزرار (من صور شاشة المهام اليومية)
THRESHOLD = 0.8              # درجة التشابه المطلوبة (من 0 لـ 1)


def shot(addr):
    """ياخد لقطة شاشة من نسخة معينة ويرجعها كصورة OpenCV"""
    r = subprocess.run(
        [ADB_PATH, "-s", addr, "exec-out", "screencap", "-p"],
        capture_output=True, timeout=30,
    )
    img = cv2.imdecode(np.frombuffer(r.stdout, dtype=np.uint8), cv2.IMREAD_COLOR)
    return img


def find_on_screen(screen, template_name, threshold=THRESHOLD):
    """يدور على صورة الزرار جوه لقطة الشاشة ويرجع نص الزرار (x, y) أو None"""
    tpl_path = os.path.join(TEMPLATES_DIR, template_name)
    tpl = cv2.imread(tpl_path)
    if tpl is None:
        raise FileNotFoundError(f"مفيش صورة {tpl_path}")
    res = cv2.matchTemplate(screen, tpl, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(res)
    if max_val >= threshold:
        h, w = tpl.shape[:2]
        return (max_loc[0] + w // 2, max_loc[1] + h // 2)
    return None


def tap(addr, x, y):
    """يدوس على نقطة في الشاشة"""
    subprocess.run([ADB_PATH, "-s", addr, "shell", "input", "tap", str(x), str(y)], timeout=10)


def tap_if_found(addr, template_name, threshold=THRESHOLD, wait_after=2):
    """لو لقى الزرار يدوس عليه ويرجع True، غير كده يرجع False"""
    screen = shot(addr)
    if screen is None:
        return False
    pos = find_on_screen(screen, template_name, threshold)
    if pos is None:
        return False
    tap(addr, pos[0], pos[1])
    time.sleep(wait_after)
    return True


def run_instance(addr):
    """الخطوات اللي البوت بيعملها في نسخة واحدة - هنكملها لما تجيلنا صور الأزرار"""
    # مثال على الاستخدام بعد ما نحط صور الأزرار في مجلد templates:
    #
    # tap_if_found(addr, "daily-tasks-button.png")   # افتح شاشة المهام اليومية
    # tap_if_found(addr, "collect-button.png")        # دوس جمع
    # tap_if_found(addr, "close-button.png")          # اقفل النافذة
    #
    pass


def main():
    if not os.path.exists("instances.json"):
        print("مفيش ملف instances.json - شغّل bot-02-connect.py الأول")
        sys.exit(1)
    with open("instances.json", encoding="utf-8") as f:
        instances = json.load(f)
    for inst in instances:
        addr = inst["addr"]
        print(f"--- شغال على {addr}")
        try:
            run_instance(addr)
        except Exception as e:
            print(f"[!] مشكلة في {addr}: {e}")
        time.sleep(1)  # راحة بين نسخة ونسخة
    print("خلص على كل النسخ")


if __name__ == "__main__":
    main()
