# phone-03-bot.py
# قاعدة البوت على الموبايل: يقارن الشاشة بصور الأزرار في مجلد templates ويدوس مكان الزرار
# شغال بـ numpy بس (مش محتاج opencv اللي بيتعب في التثبيت على Termux)
# شغّله بـ:  python phone-03-bot.py

import subprocess
import os
import time
import io

import numpy as np
from PIL import Image

ADB = "adb"
TEMPLATES_DIR = "templates"  # هنا هنحط صور الأزرار لما تبعتهالي وأقصّها
THRESHOLD = 0.85             # درجة التشابه المطلوبة (من 0 لـ 1)


def shot():
    """لقطة شاشة كصورة رمادية"""
    r = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)
    if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
        raise RuntimeError("التصوير فشل - أعد adb connect من ملف التجهيز")
    img = Image.open(io.BytesIO(r.stdout)).convert("L")
    return np.asarray(img, dtype=np.float32)


def _window_sums(x, h, w):
    """مجموع كل نافذة بحجم h*w في الصورة (بصورة تكاملية)"""
    ii = np.zeros((x.shape[0] + 1, x.shape[1] + 1), dtype=np.float64)
    ii[1:, 1:] = np.cumsum(np.cumsum(x.astype(np.float64), 0), 1)
    return ii[h:, w:] - ii[:-h, w:] - ii[h:, :-w] + ii[:-h, :-w]


def find_on_screen(screen, template_name, threshold=THRESHOLD):
    """يدور على صورة الزرار في لقطة الشاشة، يرجع (x, y, درجة التشابه) أو None"""
    tpl_path = os.path.join(TEMPLATES_DIR, template_name)
    tpl = np.asarray(Image.open(tpl_path).convert("L"), dtype=np.float32)
    h, w = tpl.shape
    H, W = screen.shape
    if h > H or w > W:
        return None

    # ارتباط متبادل معاير (NCC) عن طريق FFT
    tz = tpl - tpl.mean()
    tn = float(np.sqrt((tz ** 2).sum()))
    if tn == 0:
        return None
    fh, fw = H + h - 1, W + w - 1
    S = np.fft.rfft2(screen, s=(fh, fw))
    T = np.fft.rfft2(tz[::-1, ::-1], s=(fh, fw))  # مقلوبة عشان الارتباط مش الالتفاف
    corr = np.fft.irfft2(S * T, s=(fh, fw))[h - 1:H, w - 1:W]

    N = h * w
    sum1 = _window_sums(screen, h, w)
    sum2 = _window_sums(screen ** 2, h, w)
    var = sum2 - (sum1 ** 2) / N
    denom = np.sqrt(np.clip(var, 0, None)) * tn
    ncc = corr / np.where(denom > 0, denom, 1.0)

    iy, ix = np.unravel_index(np.argmax(ncc), ncc.shape)
    score = float(ncc[iy, ix])
    if score >= threshold:
        return (int(ix + w // 2), int(iy + h // 2), score)
    return None


def tap(x, y):
    """يدوس على نقطة في الشاشة"""
    subprocess.run([ADB, "shell", "input", "tap", str(int(x)), str(int(y))], timeout=10)


def tap_if_found(template_name, threshold=THRESHOLD, wait_after=2):
    """لو لقى الزرار يدوس عليه ويرجع True، غير كده يرجع False"""
    found = find_on_screen(shot(), template_name, threshold)
    if found is None:
        return False
    tap(found[0], found[1])
    print(f"دست على {template_name} عند ({found[0]}, {found[1]}) تشابه {found[2]:.2f}")
    time.sleep(wait_after)
    return True


def run_once():
    """خطوات المهام اليومية - هنملاها لما تبعتلي صور الشاشات، مثال:
    tap_if_found("daily-button.png")   # افتح شاشة المهام اليومية
    tap_if_found("collect-button.png") # دوس جمع
    tap_if_found("close-button.png")   # اقفل النافذة
    """
    pass


if __name__ == "__main__":
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    run_once()
    print("خلص.")
