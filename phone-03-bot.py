# phone-03-bot.py
# بوت الفاتحون على الموبايل - نسخة 1.1
# بيعمل: قفل نافذة المظروف، التسجيل اليومي، واستلام مكافآت المهام الجاهزة (إستلام)
# أمان: زرار الاستلام بيتأكد من النص اللي عليه قبل ما يدوس، فمستحيل يدوس على زرار بفلوس
# لازم اللعبة تكون مفتوحة على الشاشة الرئيسية قبل التشغيل
# بعد git clone القوالب بتتفكّ لوحدها أول تشغيل من templates_b64.py
# شغّله بـ:  python phone-03-bot.py

import subprocess
import os
import sys
import time
import io

import numpy as np
from PIL import Image

ADB = "adb"
TEMPLATES_DIR = "templates"

# أماكن ثابتة على شاشة 1200x1920
TASKS_BTN   = (694, 1770)  # زرار المهام في الشريط السفلي
GIFTS_LAMP  = (78, 361)    # مصباح الهدايا في الرئيسية
CHECKIN_TAB = (496, 390)   # تبويب التسجيل جوه شاشة الهدايا
DAILY_TAB   = (595, 237)   # تبويب المهام اليومية (لو مش متفتح)

# منطقة النص جوه صور الأزرار الكاملة (x1, y1, x2, y2)
CHECKIN_BAND = (148, 26, 268, 72)

_tpl_cache = {}


def template(name):
    if name not in _tpl_cache:
        path = None
        for d in (TEMPLATES_DIR, "."):
            p = os.path.join(d, name)
            if os.path.exists(p):
                path = p
                break
        if path is None:
            raise RuntimeError("مفيش صورة القالب: " + name)
        _tpl_cache[name] = np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    return _tpl_cache[name]


def shot():
    r = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)
    if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
        raise RuntimeError("التصوير فشل - أعد adb connect من ملف التجهيز")
    return np.asarray(Image.open(io.BytesIO(r.stdout)).convert("L"), dtype=np.float32)


def _window_sums(x, h, w):
    ii = np.zeros((x.shape[0] + 1, x.shape[1] + 1), dtype=np.float64)
    ii[1:, 1:] = np.cumsum(np.cumsum(x.astype(np.float64), 0), 1)
    return ii[h:, w:] - ii[:-h, w:] - ii[h:, :-w] + ii[:-h, :-w]


def ncc_map(screen, tpl):
    h, w = tpl.shape
    H, W = screen.shape
    if h > H or w > W:
        return None
    tz = tpl - tpl.mean()
    tn = float(np.sqrt((tz ** 2).sum()))
    if tn == 0:
        return None
    fh, fw = H + h - 1, W + w - 1
    S = np.fft.rfft2(screen, s=(fh, fw))
    T = np.fft.rfft2(tz[::-1, ::-1], s=(fh, fw))
    corr = np.fft.irfft2(S * T, s=(fh, fw))[h - 1:H, w - 1:W]
    N = h * w
    sum1 = _window_sums(screen, h, w)
    sum2 = _window_sums(screen ** 2, h, w)
    var = sum2 - (sum1 ** 2) / N
    denom = np.sqrt(np.clip(var, 0, None)) * tn
    out = np.zeros_like(corr)
    np.divide(corr, denom, out=out, where=denom > 1.0)
    return out


def ncc_score(a, b):
    az = a - a.mean()
    bz = b - b.mean()
    an = float(np.sqrt((az ** 2).sum()))
    bn = float(np.sqrt((bz ** 2).sum()))
    if an == 0 or bn == 0:
        return 0.0
    return float((az * bz).sum() / (an * bn))


def find_all(screen, tpl_name, threshold, limit=6):
    """يرجع قائمة (x, y, score) لأماكن القالب - x,y ركن الشمال فوق"""
    tpl = template(tpl_name)
    m = ncc_map(screen, tpl)
    if m is None:
        return []
    h, w = tpl.shape
    work = m.copy()
    out = []
    for _ in range(limit):
        iy, ix = np.unravel_index(np.argmax(work), work.shape)
        score = float(work[iy, ix])
        if score < threshold:
            break
        out.append((int(ix), int(iy), score))
        y1, y2 = max(0, iy - h), min(work.shape[0], iy + h)
        x1, x2 = max(0, ix - w), min(work.shape[1], ix + w)
        work[y1:y2, x1:x2] = -1
    return out


def find_one(screen, tpl_name, threshold):
    c = find_all(screen, tpl_name, threshold, limit=1)
    return c[0] if c else None


def find_button(screen, full_name, txt_name, band, thr_full=0.72, thr_txt=0.80,
                min_x=None, max_x=None):
    """مرحلتين: يلاقي الزرار كامل وبعدين يتأكد من النص اللي عليه"""
    full = template(full_name)
    txt = template(txt_name)
    fh, fw = full.shape
    th, tw = txt.shape
    bx1, by1, bx2, by2 = band
    if (bx2 - bx1) != tw or (by2 - by1) != th:
        raise RuntimeError("مقاس النص مش مطابق للقالب: " + txt_name)
    for (x, y, score) in find_all(screen, full_name, thr_full):
        cx, cy = x + fw // 2, y + fh // 2
        if min_x is not None and cx < min_x:
            continue
        if max_x is not None and cx > max_x:
            continue
        region = screen[y + by1:y + by2, x + bx1:x + bx2]
        if region.shape != txt.shape:
            continue
        if ncc_score(region, txt) >= thr_txt:
            return (cx, cy)
    return None


def find_istalam(screen, threshold=0.80, max_x=500):
    """يلاقي أزرار إستلام عن طريق النص نفسه (مش شكل الزرار) عشان الأزرار مقاساتها بتتغير.
    النص بيميزها عن أزرار الفلوس: متدوسش أبدًا على حاجة عليها سعر."""
    tpl = template("tpl-istalam-txt.png")
    th, tw = tpl.shape
    for (x, y, score) in find_all(screen, "tpl-istalam-txt.png", threshold):
        cx, cy = x + tw // 2, y + th // 2
        if cx <= max_x:
            return (cx, cy)
    return None


def tap(x, y):
    subprocess.run([ADB, "shell", "input", "tap", str(int(x)), str(int(y))], timeout=10)


def back():
    subprocess.run([ADB, "shell", "input", "keyevent", "4"], timeout=10)


def tap_template(tpl_name, threshold=0.85, wait_after=2):
    found = find_one(shot(), tpl_name, threshold)
    if found is None:
        return False
    h, w = template(tpl_name).shape
    tap(found[0] + w // 2, found[1] + h // 2)
    time.sleep(wait_after)
    return True


def leave_screen(anchor_full):
    """اطلع من الشاشة الحالية: دوس Back لحد ما الزرار المميز ليها يختفي"""
    for _ in range(3):
        if find_one(shot(), anchor_full, 0.75) is None:
            return
        back()
        time.sleep(1)


def run_once():
    # 1) قفل نافذة المظروف لو مفتوحة
    if tap_template("tpl-close-x.png"):
        print("قفلت نافذة المظروف")

    # 2) التسجيل اليومي
    tap(*GIFTS_LAMP)
    time.sleep(3)
    tap(*CHECKIN_TAB)
    time.sleep(2)
    pos = find_button(shot(), "tpl-checkin.png", "tpl-checkin-txt.png",
                      CHECKIN_BAND, min_x=700)
    if pos:
        tap(*pos)
        print("سجّلت الحضور اليومي")
        time.sleep(3)
    else:
        print("زرار التسجيل مش موجود (غالبًا سجلت النهارده)")
    leave_screen("tpl-checkin.png")

    # 3) شاشة المهام اليومية
    tap(*TASKS_BTN)
    time.sleep(3)
    if find_one(shot(), "tpl-tab-daily.png", 0.80) is None:
        tap(*DAILY_TAB)
        time.sleep(2)
    if find_one(shot(), "tpl-tab-daily.png", 0.80) is None:
        print("مقدرتش أفتح شاشة المهام اليومية")
        return

    # 4) استلام مكافآت المهام الجاهزة (نص إستلام بس - مستحيل يطابق زرار عليه سعر)
    for _ in range(8):
        pos = find_istalam(shot())
        if pos is None:
            break
        tap(*pos)
        print("استلمت مكافأة مهمة")
        time.sleep(3)

    leave_screen("tpl-tab-daily.png")
    print("خلص المهام.")


def _bootstrap_templates():
    """بعد git clone: فكّ صور القوالب من templates_b64.py لو الملفات مش موجودة"""
    try:
        import templates_b64
    except ImportError:
        return []
    return templates_b64.ensure_templates(".")


def main():
    written = _bootstrap_templates()
    if written:
        print("فكيت " + str(len(written)) + " قوالب من الملف المضمّن")
    if not os.path.isdir(TEMPLATES_DIR) and not os.path.exists("tpl-close-x.png"):
        print("مفيش صور القوالب - نزّل ملفات tpl-*.png جنب السكربت الأول")
        sys.exit(1)
    try:
        run_once()
    except RuntimeError as e:
        print(str(e))


if __name__ == "__main__":
    main()
