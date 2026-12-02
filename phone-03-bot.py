# phone-03-bot.py
# بوت الفاتحون على الموبايل - نسخة 2.4 (مصباح الهدايا وتبويباته بقت بالصورة مش إحداثيات + اللقطات بتتنسخ في التنزيلات لوحدها + ملف واحد شامل + شال Back خالص)
# بيعمل: قفل نافذة المظروف، التسجيل اليومي، واستلام مكافآت المهام الجاهزة (إستلام)
# أمان: زرار الاستلام بيتأكد من النص اللي عليه قبل ما يدوس، فمستحيل يدوس على زرار بفلوس
# لازم اللعبة تكون مفتوحة على الشاشة الرئيسية قبل التشغيل
# بعد git clone القوالب بتتفكّ لوحدها أول تشغيل من templates_b64.py
# شغّله بـ:  python phone-03-bot.py
# بعد التشغيل ابعت ملفات مجلد debug عشان نشوف اللي البوت شافه بالظبط

import subprocess
import shutil
import os
import sys
import time
import io

import numpy as np
from PIL import Image

ADB = "adb"
TEMPLATES_DIR = "templates"
DEBUG_DIR = "debug"
GAME_PKG = "com.igg.android.conquerors"  # اسم حزمة اللعبة (من dumpsys)

# أماكن ثابتة على شاشة 1200x1920
TASKS_BTN   = (694, 1770)  # زرار المهام في الشريط السفلي
GIFTS_LAMP  = (78, 361)    # مصباح الهدايا في الرئيسية
CHECKIN_TAB = (496, 390)   # تبويب التسجيل جوه شاشة الهدايا
DAILY_TAB   = (595, 237)   # تبويب المهام اليومية (لو مش متفتح)

# منطقة النص جوه صور الأزرار الكاملة (x1, y1, x2, y2)
CHECKIN_BAND = (148, 26, 268, 72)

# مقاسات بديلة للمطابقة (لو شاشة الموبايل بتعرض اللعبة بمقاس مختلف شوية)
SCALES = (1.0, 1.06, 0.94, 1.12, 0.88)

_tpl_cache = {}
_dbg_lines = []
_ROTATE = 0  # تصحيح اتجاه لقطة screencap: 0=بدون، 1 أو 3 = تدوير 90 درجة


def dbg(msg):
    line = time.strftime("%H:%M:%S") + " " + msg
    _dbg_lines.append(line)
    print(line)


def flush_debug():
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        with open(os.path.join(DEBUG_DIR, "log.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(_dbg_lines) + "\n")
    except Exception:
        pass


def template(name, scale=1.0):
    key = (name, scale)
    if key not in _tpl_cache:
        path = None
        for d in (TEMPLATES_DIR, "."):
            p = os.path.join(d, name)
            if os.path.exists(p):
                path = p
                break
        if path is None:
            raise RuntimeError("مفيش صورة القالب: " + name)
        img = Image.open(path).convert("L")
        if scale != 1.0:
            w, h = img.size
            img = img.resize((max(1, int(round(w * scale))),
                              max(1, int(round(h * scale)))))
        _tpl_cache[key] = np.asarray(img, dtype=np.float32)
    return _tpl_cache[key]


def shot(save_as=None):
    r = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)
    if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
        raise RuntimeError("التصوير فشل - أعد adb connect من ملف التجهيز")
    img = Image.open(io.BytesIO(r.stdout)).convert("L")
    if _ROTATE:
        img = img.transpose(Image.ROTATE_90 if _ROTATE == 1 else Image.ROTATE_270)
    if save_as:
        try:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            img.save(os.path.join(DEBUG_DIR, save_as))
        except Exception:
            pass
    return np.asarray(img, dtype=np.float32)


def screen_size():
    r = subprocess.run([ADB, "shell", "wm", "size"], capture_output=True, timeout=10)
    return r.stdout.decode("utf-8", "replace").strip()


def device_info():
    """يسجّل التطبيق اللي في المقدمة واتجاه الشاشة الحالي"""
    r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
    txt = r.stdout.decode("utf-8", "replace")
    for line in txt.splitlines():
        if "mCurrentFocus" in line or "mCurrentRotation" in line or "SurfaceOrientation" in line:
            dbg("debug device: " + line.strip())
    r = subprocess.run([ADB, "shell", "dumpsys", "activity", "lru"], capture_output=True, timeout=20)
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        if "topResumedActivity" in line.lower() or "mResumedActivity" in line:
            dbg("debug device: " + line.strip())
            break


def fix_orientation(screen):
    """لو اللقطة أفقية والمتوقع رأسي: حاول يثبّت الجهاز على رأسي، ولو مرفض دوّر الصورة نفسها.
    يرجع اللقطة الجاهزة بعد التصحيح."""
    global _ROTATE
    H, W = screen.shape
    if W <= H:
        return screen  # رأسي زي المتوقع
    dbg("debug orientation: اللقطة أفقية %dx%d - بحاول أثبّت الجهاز رأسي" % (W, H))
    subprocess.run([ADB, "shell", "settings", "put", "system", "accelerometer_rotation", "0"], timeout=10)
    subprocess.run([ADB, "shell", "settings", "put", "system", "user_rotation", "0"], timeout=10)
    time.sleep(3)
    s2 = shot()
    H2, W2 = s2.shape
    if W2 <= H2:
        dbg("debug orientation: الجهاز اتحوّل رأسي %dx%d" % (W2, H2))
        return s2
    # الجهاز رفض يتحوّل: دوّر الصورة وجرب الاتجاهين، واختار اللي القالب بيطابق فيه أحسن
    import numpy as _np
    best_k, best_sc = 1, -1.0
    for k in (1, 3):
        rot = _np.rot90(s2, k).copy()
        b = best_match(rot, "tpl-home-tasks.png", scales=(1.0,))
        sc = b[0] if b else -1.0
        dbg("debug orientation: rot90 k=%d home-best=%.3f" % (k, sc))
        if sc > best_sc:
            best_k, best_sc = k, sc
    _ROTATE = best_k
    dbg("debug orientation: هدوّر كل لقطة k=%d (score=%.3f)" % (best_k, best_sc))
    return _np.rot90(s2, best_k).copy()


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


def find_all_scaled(screen, tpl_name, threshold, scale, limit=6):
    """يرجع قائمة (x, y, score, scale) لأماكن القالب على مقاس واحد"""
    tpl = template(tpl_name, scale)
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
        out.append((int(ix), int(iy), score, scale))
        y1, y2 = max(0, iy - h), min(work.shape[0], iy + h)
        x1, x2 = max(0, ix - w), min(work.shape[1], ix + w)
        work[y1:y2, x1:x2] = -1
    return out


def best_match(screen, tpl_name, scales=SCALES):
    """أحسن نتيجة للقالب عبر كل المقاسات: (score, x, y, scale) أو None"""
    best = None
    for s in scales:
        tpl = template(tpl_name, s)
        m = ncc_map(screen, tpl)
        if m is None:
            continue
        iy, ix = np.unravel_index(np.argmax(m), m.shape)
        sc = float(m[iy, ix])
        if best is None or sc > best[0]:
            best = (sc, int(ix), int(iy), s)
    return best


def dbg_best(screen, tag, tpl_name):
    b = best_match(screen, tpl_name)
    if b is None:
        dbg("debug %s %s: مفيش تطابق خالص" % (tag, tpl_name))
    else:
        dbg("debug %s %s: best=%.3f scale=%.2f at=(%d,%d)" % (tag, tpl_name, b[0], b[3], b[1], b[2]))


def find_one(screen, tpl_name, threshold, scales=(1.0,)):
    for s in scales:
        c = find_all_scaled(screen, tpl_name, threshold, s, limit=1)
        if c:
            x, y, score, _ = c[0]
            return (x, y, score, s)
    return None


def find_button(screen, full_name, txt_name, band, thr_full=0.72, thr_txt=0.80,
                min_x=None, max_x=None, scales=SCALES):
    """مرحلتين: يلاقي الزرار كامل وبعدين يتأكد من النص اللي عليه"""
    bx1, by1, bx2, by2 = band
    best_dbg = None
    for s in scales:
        full = template(full_name, s)
        txt = template(txt_name, s)
        fh, fw = full.shape
        th, tw = txt.shape
        sband = (int(round(bx1 * s)), int(round(by1 * s)),
                 int(round(bx2 * s)), int(round(by2 * s)))
        if (sband[2] - sband[0]) != tw or (sband[3] - sband[1]) != th:
            continue
        for (x, y, score, _) in find_all_scaled(screen, full_name, thr_full, s):
            cx, cy = x + fw // 2, y + fh // 2
            if best_dbg is None or score > best_dbg:
                best_dbg = score
            if min_x is not None and cx < min_x:
                continue
            if max_x is not None and cx > max_x:
                continue
            region = screen[y + sband[1]:y + sband[3], x + sband[0]:x + sband[2]]
            if region.shape != txt.shape:
                continue
            if ncc_score(region, txt) >= thr_txt:
                return (cx, cy)
    return None


def find_istalam(screen, threshold=0.80, max_x=500, scales=SCALES):
    """يلاقي أزرار إستلام عن طريق النص نفسه (مش شكل الزرار) عشان الأزرار مقاساتها بتتغير.
    النص بيميزها عن أزرار الفلوس: متدوسش أبدًا على حاجة عليها سعر."""
    for s in scales:
        th, tw = template("tpl-istalam-txt.png", s).shape
        for (x, y, score, _) in find_all_scaled(screen, "tpl-istalam-txt.png", threshold, s):
            cx, cy = x + tw // 2, y + th // 2
            if cx <= max_x:
                return (cx, cy)
    return None


def tap(x, y):
    subprocess.run([ADB, "shell", "input", "tap", str(int(x)), str(int(y))], timeout=10)


def swipe(x1, y1, x2, y2, dur=300):
    subprocess.run([ADB, "shell", "input", "swipe", str(int(x1)), str(int(y1)),
                    str(int(x2)), str(int(y2)), str(int(dur))], timeout=10)


def back():
    subprocess.run([ADB, "shell", "input", "keyevent", "4"], timeout=10)


def foreground_pkg():
    """يرجع GAME_PKG لو اللعبة في المقدمة، وغير كده وصف التركيز الحالي أو None"""
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            if "mCurrentFocus" in line:
                if GAME_PKG in line:
                    return GAME_PKG
                return line.strip()
    except Exception:
        pass
    return None


def game_back(s):
    """يرجع خطوة لورا بسهم الرجوع الذهبي اللي جوه اللعبة (فوق شمال).
    ممنوع نستخدم زرار Back بتاع أندرويد خالص - بيطلع من اللعبة."""
    found = find_one(s, "tpl-back-arrow.png", 0.85, scales=(1.0, 1.06, 0.94))
    if found:
        x, y, score, sc = found
        h, w = template("tpl-back-arrow.png", sc).shape
        dbg("debug back: سهم اللعبة score=%.2f مركز=(%d,%d)" % (score, x + w // 2, y + h // 2))
        tap(x + w // 2, y + h // 2)
        return True
    dbg("debug back: سهم اللعبة مش موجود في الشاشة دي")
    return False


def wake_and_unlock():
    """يصحّي الشاشة لو مطفية ويفتح قفل الشاشة البسيط بسحب لفوق.
    لو الموبايل متقفل بباسوورد/بصمة مش هنعرف نفتحه - لازم يكون مفتوح."""
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "power"], capture_output=True, timeout=20)
        out = r.stdout.decode("utf-8", "replace")
    except Exception:
        out = ""
    was_asleep = ("mWakefulness=Awake" not in out) and ("mWakefulness=1" not in out)
    if was_asleep:
        dbg("debug wake: الشاشة كانت مطفية - صحّيتها")
        subprocess.run([ADB, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=10)
        time.sleep(2)
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
        w = r.stdout.decode("utf-8", "replace")
    except Exception:
        w = ""
    locked = ("mDreamingLockscreen=true" in w) or ("mShowingLockscreen=true" in w) or ("isStatusBarKeyguard=true" in w)
    if was_asleep or locked:
        dbg("debug wake: بسحب لفوق عشان أفتح القفل")
        subprocess.run([ADB, "shell", "input", "swipe", "600", "1700", "600", "600", "300"], timeout=10)
        time.sleep(1)


def ensure_game_ready():
    """يتأكد إن اللعبة في المقدمة قبل أي خطوة مهمة.
    لو التركيز راح لتطبيق تاني (المستخدم فتح واتساب مثلًا)، بيرجّع اللعبة
    ويستنى الشاشة الرئيسية قبل ما ندوس على أي زرار."""
    if foreground_pkg() == GAME_PKG:
        return True
    dbg("debug fg: اللعبة مش في المقدمة قبل الخطوة - برجّعها")
    relaunch_game()
    return wait_for_home()


_LAST_POKE = [0.0]


def poke_screen():
    """يمدّ عداد إطفاء الشاشة من غير ما يغيّر أي إعداد في النظام:
    بيبعت زرار وهمي كل ٢٠ ثانية كأن المستخدم لمس الشاشة، فالشاشة متطفيش في نص الشغل.
    مفيش أي إعداد بيتغيّر، فمفيش حاجة محتاجة ترجع لو البوت اتقفل بالقوة."""
    if time.time() - _LAST_POKE[0] < 20:
        return
    _LAST_POKE[0] = time.time()
    try:
        subprocess.run([ADB, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=10)
    except Exception:
        pass


def relaunch_game():
    """يفتح اللعبة أو يجيبها للمقدمة - الطريقة الوحيدة المسموحة للخروج من شاشة مجهولة"""
    dbg("debug relaunch: إعادة فتح اللعبة")
    subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                    "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
    time.sleep(5)


def ensure_game():
    """يتأكد إن اللعبة في المقدمة، ولو خرجت يفتحها تاني ويستنى الرئيسية"""
    fg = foreground_pkg()
    if fg == GAME_PKG:
        return True
    dbg("debug fg: اللعبة مش في المقدمة: " + str(fg))
    print("اللعبة قفلت - بفتحها تاني")
    subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                    "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
    time.sleep(5)
    return wait_for_home(timeout=120)


def tap_template(screen, tpl_name, threshold=0.85, wait_after=2, scales=SCALES):
    found = find_one(screen, tpl_name, threshold, scales)
    if found is None:
        return False
    x, y, score, s = found
    h, w = template(tpl_name, s).shape
    tap(x + w // 2, y + h // 2)
    time.sleep(wait_after)
    return True


def wait_screen(tpl_name, threshold, tries=3, delay=2, scales=SCALES, tag=""):
    """يستنى شاشة تظهر: يرجع (screen, found_bool)"""
    s = None
    for i in range(tries):
        s = shot()
        b = best_match(s, tpl_name, scales)
        if b:
            dbg("debug %s %s try%d: best=%.3f scale=%.2f at=(%d,%d)"
                % (tag, tpl_name, i + 1, b[0], b[3], b[1], b[2]))
            if b[0] >= threshold:
                return s, True
        else:
            dbg("debug %s %s try%d: مفيش تطابق" % (tag, tpl_name, i + 1))
        time.sleep(delay)
    return s, False


def leave_screen(anchor_full):
    """اطلع من الشاشة الحالية: دوس Back لحد ما الزرار المميز ليها يختفي (بأمان)"""
    for _ in range(3):
        s = shot()
        if find_one(s, anchor_full, 0.75) is None:
            return
        if not game_back(s):
            return
        time.sleep(1)


def close_popups(s):
    """يقفل أي نافذة منبثقة معروفة (مظروف أو عرض ترويجي).
    أمان: بيدوس على علامة X بالظبط - أبدًا على أي زرار تاني في النافذة، وزرار الشراء بعيد عن X."""
    for tpl in ("tpl-close-x.png", "tpl-popup-x.png"):
        found = find_one(s, tpl, 0.85, scales=(1.0, 1.06, 0.94))
        if found:
            x, y, score, sc = found
            h, w = template(tpl, sc).shape
            dbg("debug popup: لقيت %s score=%.2f مركز=(%d,%d)" % (tpl, score, x + w // 2, y + h // 2))
            tap(x + w // 2, y + h // 2)
            return True
    return False


def any_popup(s):
    for tpl in ("tpl-close-x.png", "tpl-popup-x.png"):
        if find_one(s, tpl, 0.85, scales=(1.0,)):
            return True
    return False


def wait_for_home(timeout=180, poll=4):
    """يستنى لحد ما الشاشة الرئيسية تظهر، ويقفل أي نافذة منبثقة في الطريق"""
    deadline = time.time() + timeout
    n = 0
    x_strikes = 0
    while time.time() < deadline:
        n += 1
        poke_screen()
        s = shot()
        if n % 5 == 1:
            # صوّر شاشة الانتظار كل شوية: لو اللعبة وقفت على شاشة تحميل هنشوفها
            try:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                Image.fromarray(s.astype(np.uint8)).save(
                    os.path.join(DEBUG_DIR, "0%d-poll.png" % min(n // 5, 8)))
            except Exception:
                pass
        if foreground_pkg() != GAME_PKG:
            dbg("debug fg: اللعبة مش في المقدمة - بفتحها تاني")
            try:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                Image.fromarray(s.astype(np.uint8)).save(os.path.join(DEBUG_DIR, "09-fg-lost.png"))
            except Exception:
                pass
            subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                            "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
            time.sleep(5)
            continue
        if close_popups(s):
            time.sleep(2)
            if any_popup(shot()):
                x_strikes += 1
                if x_strikes >= 3:
                    # علامة X واضحة بس مش بتقفل: جرب سهم اللعبة، ولو مفيش افتح اللعبة من الأول
                    dbg("debug popup: X موجود بس النافذة لسه مفتوحة")
                    if not game_back(shot()):
                        relaunch_game()
                    x_strikes = 0
                    time.sleep(2)
            else:
                x_strikes = 0
            continue
        b = best_match(s, "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if b:
            dbg("debug home poll%d: best=%.3f scale=%.2f at=(%d,%d)" % (n, b[0], b[3], b[1], b[2]))
            if b[0] >= 0.85:
                print("اللعبة فتحت على الشاشة الرئيسية")
                return True
        time.sleep(poll)
    shot("00-timeout.png")
    return False


def return_to_home(timeout=90, poll=2):
    """يرجع للشاشة الرئيسية من أي شاشة داخلية، من غير ما يقفل اللعبة أبدًا.
    الترتيب: منبثقة؟ اقفلها. سهم اللعبة؟ دوس عليه. شاشة مجهولة؟ استنى، وبعد ٤ محاولات افتح اللعبة من الأول."""
    deadline = time.time() + timeout
    strikes = 0
    while time.time() < deadline:
        poke_screen()
        s = shot()
        if foreground_pkg() != GAME_PKG:
            relaunch_game()
            continue
        b = best_match(s, "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if b:
            dbg("debug rth: home best=%.3f scale=%.2f" % (b[0], b[3]))
            if b[0] >= 0.85:
                return True
        if close_popups(s):
            time.sleep(2)
            strikes = 0
            continue
        if game_back(s):
            time.sleep(2)
            strikes = 0
            continue
        strikes += 1
        dbg("debug rth: لا سهم ولا منبثقة (محاولة %d)" % strikes)
        if strikes >= 4:
            relaunch_game()
            return wait_for_home(timeout=120)
        time.sleep(poll)
    shot("19-rth-timeout.png")
    return False


def run_once():
    wake_and_unlock()
    s0 = shot()
    dbg("debug screen: " + screen_size() + " shot-shape=%dx%d" % (s0.shape[1], s0.shape[0]))
    device_info()
    s0 = fix_orientation(s0)
    if _ROTATE:
        dbg("debug screen after-rotate: %dx%d" % (s0.shape[1], s0.shape[0]))
    shot("00-start.png")
    if not wait_for_home():
        print("اللعبة مفتحتش على الشاشة الرئيسية في ٣ دقايق - افتحها واستنى التحميل يخلص وجرب تاني")
        return
    s0 = shot("01-home.png")
    dbg_best(s0, "start", "tpl-close-x.png")
    dbg_best(s0, "start", "tpl-tab-daily.png")

    # 1) قفل نافذة المظروف لو مفتوحة
    if tap_template(s0, "tpl-close-x.png"):
        print("قفلت نافذة المظروف")

    # 2) التسجيل اليومي
    if not ensure_game_ready():
        print("مقدرتش أرجّع اللعبة للمقدمة قبل التسجيل - ابعت debug/log.txt")
        return
    # المصباح بيتدور عليه بالصورة (مش إحداثيات ثابتة) لأن مكانه بيتحرك
    lamp_ok = False
    for attempt in range(3):
        s = shot()
        found = find_one(s, "tpl-lamp.png", 0.80, scales=(1.0, 1.06, 0.94))
        if not found:
            dbg("debug gifts: مصباح الهدايا مش موجود (محاولة %d)" % (attempt + 1))
            break
        x, y, score, sc = found
        h, w = template("tpl-lamp.png", sc).shape
        cx, cy = x + w // 2, y + h // 2
        dbg("debug gifts: المصباح score=%.2f مركز=(%d,%d)" % (score, cx, cy))
        tap(cx, cy)
        time.sleep(4)
        b = best_match(shot(), "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if not b or b[0] < 0.85:
            lamp_ok = True
            break
        dbg("debug gifts: لسه على الرئيسية بعد الضغط (محاولة %d)" % (attempt + 1))
    if not lamp_ok:
        print("شاشة الهدايا مفتحتش - بعدّي خطوة التسجيل")
    else:
        # تبويب التسجيل بيتدور عليه بقالب النص، ولو مش ظاهر بنسكرول صف التبويبات
        for attempt in range(3):
            s = shot()
            t = find_one(s, "tpl-tab-checkin-txt.png", 0.80, scales=SCALES)
            if t:
                x, y, score, sc = t
                h, w = template("tpl-tab-checkin-txt.png", sc).shape
                cx, cy = x + w // 2, y + h // 2
                dbg("debug checkin-tab: score=%.2f مركز=(%d,%d)" % (score, cx, cy))
                tap(cx, max(cy - 100, 150))
                time.sleep(2)
                break
            dbg("debug checkin-tab: مش ظاهر (محاولة %d) - بسكرول الصف" % (attempt + 1))
            if attempt % 2 == 0:
                swipe(300, 300, 900, 300)
            else:
                swipe(900, 300, 300, 300)
            time.sleep(2)
        s1 = shot("10-gifts.png")
        dbg_best(s1, "gifts", "tpl-checkin.png")
        pos = find_button(s1, "tpl-checkin.png", "tpl-checkin-txt.png",
                          CHECKIN_BAND, min_x=700)
        if pos:
            tap(*pos)
            print("سجّلت الحضور اليومي")
            time.sleep(3)
            shot("15-after-checkin.png")
        else:
            print("زرار التسجيل مش موجود (غالبًا سجلت النهارده)")
    # 2ب) تبويب جوائز الترقية (لو موجود): افتحه واستلم اللي جاهز
    s = shot()
    if close_popups(s):
        time.sleep(2)
        s = shot()
    t = lamp_ok and find_one(s, "tpl-tab-tarqia-txt.png", 0.80, scales=SCALES)
    if t:
        x, y, score, sc = t
        h, w = template("tpl-tab-tarqia-txt.png", sc).shape
        dbg("debug tarqia: tab best=%.2f scale=%.2f at=(%d,%d)" % (score, sc, x, y))
        tap(x + w // 2, max(y + h // 2 - 100, 150))
        time.sleep(3)
        s = shot("18-tarqia.png")
        for _ in range(6):
            pos = find_istalam(s)
            if pos is None:
                if close_popups(s):
                    time.sleep(2)
                    s = shot()
                    continue
                break
            tap(*pos)
            print("استلمت جائزة ترقية")
            time.sleep(3)
            s = shot()
    else:
        dbg("debug tarqia: التبويب مش موجود في شاشة الهدايا")

    if not return_to_home():
        print("مقدرتش أرجع للشاشة الرئيسية بعد التسجيل - ابعت ملفات مجلد debug")
        return
    shot("16-home-again.png")

    # 3) شاشة المهام اليومية (مع إعادة محاولة)
    opened = False
    for attempt in range(2):
        if not ensure_game():
            print("اللعبة مش راضية تفتح - ابعت ملفات مجلد debug")
            return
        if not ensure_game_ready():
            print("مقدرتش أرجّع اللعبة للمقدمة قبل المهام - ابعت debug/log.txt")
            return
        tap(*TASKS_BTN)
        time.sleep(3)
        shot("17-tasks-try%d.png" % (attempt + 1))
        s2, ok = wait_screen("tpl-tab-daily.png", 0.78, tries=2, delay=2, tag="tasks")
        if not ok:
            tap(*DAILY_TAB)
            time.sleep(2)
            s2, ok = wait_screen("tpl-tab-daily.png", 0.78, tries=2, delay=2, tag="tasks-after-tab")
        if ok:
            opened = True
            break
        if not game_back(shot()):
            if not return_to_home():
                print("مقدرتش أرجع للرئيسية قبل المهام - ابعت ملفات مجلد debug")
                return
        time.sleep(2)
    s2 = shot("20-tasks.png")
    dbg_best(s2, "tasks-final", "tpl-tab-daily.png")
    dbg_best(s2, "tasks-final", "tpl-istalam-txt.png")
    if not opened:
        print("مقدرتش أفتح شاشة المهام اليومية - ابعت ملفات مجلد debug")
        return

    # 4) استلام مكافآت المهام الجاهزة (نص إستلام بس - مستحيل يطابق زرار عليه سعر)
    for _ in range(8):
        s = shot()
        pos = find_istalam(s)
        if pos is None:
            if close_popups(s):
                time.sleep(2)
                continue
            break
        tap(*pos)
        print("استلمت مكافأة مهمة")
        time.sleep(3)

    leave_screen("tpl-tab-daily.png")
    print("خلص المهام.")


_EMBEDDED_TEMPLATES = {
    "tpl-back-arrow.png": (
        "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"
        "AexWAAAAAElFTkSuQmCC"
    ),
    "tpl-checkin-txt.png": (
        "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"
        "/T/xWFiNKZp7EwAAAABJRU5ErkJggg=="
    ),
    "tpl-checkin.png": (
        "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"
    ),
    "tpl-close-x.png": (
        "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"
        "AAAASUVORK5CYII="
    ),
    "tpl-home-tasks.png": (
        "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"
        "u3VIAAAAAElFTkSuQmCC"
    ),
    "tpl-istalam-txt.png": (
        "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"
        "QmCC"
    ),
    "tpl-lamp.png": (
        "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"
    ),
    "tpl-popup-x.png": (
        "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"
        "AElFTkSuQmCC"
    ),
    "tpl-tab-checkin-txt.png": (
        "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"
    ),
    "tpl-tab-daily.png": (
        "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"
        "wkBrXQkbY2NjALCx9qI+1lhYPNEYm7jx9rvdbldEdBA0GuPVsLK3s727tz0zO1uvjy2dODM9s3Dh"
        "0tU4jgl1WK1NTk6urz3b2lznJNJk7TOUiCikF6tPv/nms/HJqenZhbMXryycPBN129aAmFRQrdbH"
        "xsaI6H/4H/+nbmcfERWgCgMiCsKqfdtut7e3N8fHJ89fuDK/sBR123FsmDkIgkqlMlarP/zu/vKj"
        "h8CxUlbfrwSIlLIqf2EWBKUIQbmoRX33CotVwvrY+I1b712++tbk9KwKNCem02212+1ut510oziJ"
        "7H12Uae9sf782crDdmtXKwRQiCiMgmBM/PzZkzPnr7713ocXrtzodttRFIFhFQb12sT07Fygw/d/"
        "8XEUdYio0RgHIhPHH/3qt2+98z7HkY29rZQaH5sem5gMKlVA0mH1xMmzU9OzF6/ebLebzKB0ODs7"
        "D6SqtfF33v/VuQtXjYmVCsIwrNfrO1vr9+583tzfzmyyAEDA4YQTQwJKKYXS11/uyFPXm5NvPDj5"
        "OiIwW7bR7mG5lCG9jRYUIGvCMFRBSEqJERZmRNYKVYBaYxCQDkAZq1x7c+iRD6/W8sISo1565P7a"
        "39nutNvbm2tbmy9Wnj6cnJipNeqa1Iu11ebuTidOKpXg4uVrU9OzYRiS9Ts1IJzEJul220lktjfX"
        "19afP3743dzC4tzC4szs/NT0bLVaB6Io7rT39x59d2/1+dP19fWFhYW5hcXxyalarVGvjYWToQpC"
        "Ioq7nfUXzx7ev9va38/doQAEYGdr/e7XX9Sq9TPnr0zPLoSV2uTUjNaaSCulgAJABOALl664zYo5"
        "SZIkiTpxFLU7z1aWnz19vL29eeLEqZm5+cmpmenpaR1UgLQkSdRpd1q7T5cfPvzuXhJ3FbqqBUgh"
        "MScmjtrNfeHEaqxkoDOtw2q13pidXZxdOBGzefjt3b393db+XrO11+12u922iZPExJIYERNFUXN/"
        "e2drnTkhcnakqECA2s39219+TqQvXb01PTMThlUiAtKWTNvapsNKKg9GkySJ0ksnzxCRUkRoCTpw"
        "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"
# بوت الفاتحون على الموبايل - نسخة 2.4 (مصباح الهدايا وتبويباته بقت بالصورة مش إحداثيات + اللقطات بتتنسخ في التنزيلات لوحدها + ملف واحد شامل + شال Back خالص)
# بيعمل: قفل نافذة المظروف، التسجيل اليومي، واستلام مكافآت المهام الجاهزة (إستلام)
# أمان: زرار الاستلام بيتأكد من النص اللي عليه قبل ما يدوس، فمستحيل يدوس على زرار بفلوس
# لازم اللعبة تكون مفتوحة على الشاشة الرئيسية قبل التشغيل
# بعد git clone القوالب بتتفكّ لوحدها أول تشغيل من templates_b64.py
# شغّله بـ:  python phone-03-bot.py
# بعد التشغيل ابعت ملفات مجلد debug عشان نشوف اللي البوت شافه بالظبط

import subprocess
import shutil
import os
import sys
import time
import io

import numpy as np
from PIL import Image

ADB = "adb"
TEMPLATES_DIR = "templates"
DEBUG_DIR = "debug"
GAME_PKG = "com.igg.android.conquerors"  # اسم حزمة اللعبة (من dumpsys)

# أماكن ثابتة على شاشة 1200x1920
TASKS_BTN   = (694, 1770)  # زرار المهام في الشريط السفلي
GIFTS_LAMP  = (78, 361)    # مصباح الهدايا في الرئيسية
CHECKIN_TAB = (496, 390)   # تبويب التسجيل جوه شاشة الهدايا
DAILY_TAB   = (595, 237)   # تبويب المهام اليومية (لو مش متفتح)

# منطقة النص جوه صور الأزرار الكاملة (x1, y1, x2, y2)
CHECKIN_BAND = (148, 26, 268, 72)

# مقاسات بديلة للمطابقة (لو شاشة الموبايل بتعرض اللعبة بمقاس مختلف شوية)
SCALES = (1.0, 1.06, 0.94, 1.12, 0.88)

_tpl_cache = {}
_dbg_lines = []
_ROTATE = 0  # تصحيح اتجاه لقطة screencap: 0=بدون، 1 أو 3 = تدوير 90 درجة


def dbg(msg):
    line = time.strftime("%H:%M:%S") + " " + msg
    _dbg_lines.append(line)
    print(line)


def flush_debug():
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        with open(os.path.join(DEBUG_DIR, "log.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(_dbg_lines) + "\n")
    except Exception:
        pass


def template(name, scale=1.0):
    key = (name, scale)
    if key not in _tpl_cache:
        path = None
        for d in (TEMPLATES_DIR, "."):
            p = os.path.join(d, name)
            if os.path.exists(p):
                path = p
                break
        if path is None:
            raise RuntimeError("مفيش صورة القالب: " + name)
        img = Image.open(path).convert("L")
        if scale != 1.0:
            w, h = img.size
            img = img.resize((max(1, int(round(w * scale))),
                              max(1, int(round(h * scale)))))
        _tpl_cache[key] = np.asarray(img, dtype=np.float32)
    return _tpl_cache[key]


def shot(save_as=None):
    r = subprocess.run([ADB, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)
    if r.returncode != 0 or not r.stdout.startswith(b"\x89PNG"):
        raise RuntimeError("التصوير فشل - أعد adb connect من ملف التجهيز")
    img = Image.open(io.BytesIO(r.stdout)).convert("L")
    if _ROTATE:
        img = img.transpose(Image.ROTATE_90 if _ROTATE == 1 else Image.ROTATE_270)
    if save_as:
        try:
            os.makedirs(DEBUG_DIR, exist_ok=True)
            img.save(os.path.join(DEBUG_DIR, save_as))
        except Exception:
            pass
    return np.asarray(img, dtype=np.float32)


def screen_size():
    r = subprocess.run([ADB, "shell", "wm", "size"], capture_output=True, timeout=10)
    return r.stdout.decode("utf-8", "replace").strip()


def device_info():
    """يسجّل التطبيق اللي في المقدمة واتجاه الشاشة الحالي"""
    r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
    txt = r.stdout.decode("utf-8", "replace")
    for line in txt.splitlines():
        if "mCurrentFocus" in line or "mCurrentRotation" in line or "SurfaceOrientation" in line:
            dbg("debug device: " + line.strip())
    r = subprocess.run([ADB, "shell", "dumpsys", "activity", "lru"], capture_output=True, timeout=20)
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        if "topResumedActivity" in line.lower() or "mResumedActivity" in line:
            dbg("debug device: " + line.strip())
            break


def fix_orientation(screen):
    """لو اللقطة أفقية والمتوقع رأسي: حاول يثبّت الجهاز على رأسي، ولو مرفض دوّر الصورة نفسها.
    يرجع اللقطة الجاهزة بعد التصحيح."""
    global _ROTATE
    H, W = screen.shape
    if W <= H:
        return screen  # رأسي زي المتوقع
    dbg("debug orientation: اللقطة أفقية %dx%d - بحاول أثبّت الجهاز رأسي" % (W, H))
    subprocess.run([ADB, "shell", "settings", "put", "system", "accelerometer_rotation", "0"], timeout=10)
    subprocess.run([ADB, "shell", "settings", "put", "system", "user_rotation", "0"], timeout=10)
    time.sleep(3)
    s2 = shot()
    H2, W2 = s2.shape
    if W2 <= H2:
        dbg("debug orientation: الجهاز اتحوّل رأسي %dx%d" % (W2, H2))
        return s2
    # الجهاز رفض يتحوّل: دوّر الصورة وجرب الاتجاهين، واختار اللي القالب بيطابق فيه أحسن
    import numpy as _np
    best_k, best_sc = 1, -1.0
    for k in (1, 3):
        rot = _np.rot90(s2, k).copy()
        b = best_match(rot, "tpl-home-tasks.png", scales=(1.0,))
        sc = b[0] if b else -1.0
        dbg("debug orientation: rot90 k=%d home-best=%.3f" % (k, sc))
        if sc > best_sc:
            best_k, best_sc = k, sc
    _ROTATE = best_k
    dbg("debug orientation: هدوّر كل لقطة k=%d (score=%.3f)" % (best_k, best_sc))
    return _np.rot90(s2, best_k).copy()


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


def find_all_scaled(screen, tpl_name, threshold, scale, limit=6):
    """يرجع قائمة (x, y, score, scale) لأماكن القالب على مقاس واحد"""
    tpl = template(tpl_name, scale)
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
        out.append((int(ix), int(iy), score, scale))
        y1, y2 = max(0, iy - h), min(work.shape[0], iy + h)
        x1, x2 = max(0, ix - w), min(work.shape[1], ix + w)
        work[y1:y2, x1:x2] = -1
    return out


def best_match(screen, tpl_name, scales=SCALES):
    """أحسن نتيجة للقالب عبر كل المقاسات: (score, x, y, scale) أو None"""
    best = None
    for s in scales:
        tpl = template(tpl_name, s)
        m = ncc_map(screen, tpl)
        if m is None:
            continue
        iy, ix = np.unravel_index(np.argmax(m), m.shape)
        sc = float(m[iy, ix])
        if best is None or sc > best[0]:
            best = (sc, int(ix), int(iy), s)
    return best


def dbg_best(screen, tag, tpl_name):
    b = best_match(screen, tpl_name)
    if b is None:
        dbg("debug %s %s: مفيش تطابق خالص" % (tag, tpl_name))
    else:
        dbg("debug %s %s: best=%.3f scale=%.2f at=(%d,%d)" % (tag, tpl_name, b[0], b[3], b[1], b[2]))


def find_one(screen, tpl_name, threshold, scales=(1.0,)):
    for s in scales:
        c = find_all_scaled(screen, tpl_name, threshold, s, limit=1)
        if c:
            x, y, score, _ = c[0]
            return (x, y, score, s)
    return None


def find_button(screen, full_name, txt_name, band, thr_full=0.72, thr_txt=0.80,
                min_x=None, max_x=None, scales=SCALES):
    """مرحلتين: يلاقي الزرار كامل وبعدين يتأكد من النص اللي عليه"""
    bx1, by1, bx2, by2 = band
    best_dbg = None
    for s in scales:
        full = template(full_name, s)
        txt = template(txt_name, s)
        fh, fw = full.shape
        th, tw = txt.shape
        sband = (int(round(bx1 * s)), int(round(by1 * s)),
                 int(round(bx2 * s)), int(round(by2 * s)))
        if (sband[2] - sband[0]) != tw or (sband[3] - sband[1]) != th:
            continue
        for (x, y, score, _) in find_all_scaled(screen, full_name, thr_full, s):
            cx, cy = x + fw // 2, y + fh // 2
            if best_dbg is None or score > best_dbg:
                best_dbg = score
            if min_x is not None and cx < min_x:
                continue
            if max_x is not None and cx > max_x:
                continue
            region = screen[y + sband[1]:y + sband[3], x + sband[0]:x + sband[2]]
            if region.shape != txt.shape:
                continue
            if ncc_score(region, txt) >= thr_txt:
                return (cx, cy)
    return None


def find_istalam(screen, threshold=0.80, max_x=500, scales=SCALES):
    """يلاقي أزرار إستلام عن طريق النص نفسه (مش شكل الزرار) عشان الأزرار مقاساتها بتتغير.
    النص بيميزها عن أزرار الفلوس: متدوسش أبدًا على حاجة عليها سعر."""
    for s in scales:
        th, tw = template("tpl-istalam-txt.png", s).shape
        for (x, y, score, _) in find_all_scaled(screen, "tpl-istalam-txt.png", threshold, s):
            cx, cy = x + tw // 2, y + th // 2
            if cx <= max_x:
                return (cx, cy)
    return None


def tap(x, y):
    subprocess.run([ADB, "shell", "input", "tap", str(int(x)), str(int(y))], timeout=10)


def swipe(x1, y1, x2, y2, dur=300):
    subprocess.run([ADB, "shell", "input", "swipe", str(int(x1)), str(int(y1)),
                    str(int(x2)), str(int(y2)), str(int(dur))], timeout=10)


def back():
    subprocess.run([ADB, "shell", "input", "keyevent", "4"], timeout=10)


def foreground_pkg():
    """يرجع GAME_PKG لو اللعبة في المقدمة، وغير كده وصف التركيز الحالي أو None"""
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            if "mCurrentFocus" in line:
                if GAME_PKG in line:
                    return GAME_PKG
                return line.strip()
    except Exception:
        pass
    return None


def game_back(s):
    """يرجع خطوة لورا بسهم الرجوع الذهبي اللي جوه اللعبة (فوق شمال).
    ممنوع نستخدم زرار Back بتاع أندرويد خالص - بيطلع من اللعبة."""
    found = find_one(s, "tpl-back-arrow.png", 0.85, scales=(1.0, 1.06, 0.94))
    if found:
        x, y, score, sc = found
        h, w = template("tpl-back-arrow.png", sc).shape
        dbg("debug back: سهم اللعبة score=%.2f مركز=(%d,%d)" % (score, x + w // 2, y + h // 2))
        tap(x + w // 2, y + h // 2)
        return True
    dbg("debug back: سهم اللعبة مش موجود في الشاشة دي")
    return False


def wake_and_unlock():
    """يصحّي الشاشة لو مطفية ويفتح قفل الشاشة البسيط بسحب لفوق.
    لو الموبايل متقفل بباسوورد/بصمة مش هنعرف نفتحه - لازم يكون مفتوح."""
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "power"], capture_output=True, timeout=20)
        out = r.stdout.decode("utf-8", "replace")
    except Exception:
        out = ""
    was_asleep = ("mWakefulness=Awake" not in out) and ("mWakefulness=1" not in out)
    if was_asleep:
        dbg("debug wake: الشاشة كانت مطفية - صحّيتها")
        subprocess.run([ADB, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=10)
        time.sleep(2)
    try:
        r = subprocess.run([ADB, "shell", "dumpsys", "window"], capture_output=True, timeout=20)
        w = r.stdout.decode("utf-8", "replace")
    except Exception:
        w = ""
    locked = ("mDreamingLockscreen=true" in w) or ("mShowingLockscreen=true" in w) or ("isStatusBarKeyguard=true" in w)
    if was_asleep or locked:
        dbg("debug wake: بسحب لفوق عشان أفتح القفل")
        subprocess.run([ADB, "shell", "input", "swipe", "600", "1700", "600", "600", "300"], timeout=10)
        time.sleep(1)


def ensure_game_ready():
    """يتأكد إن اللعبة في المقدمة قبل أي خطوة مهمة.
    لو التركيز راح لتطبيق تاني (المستخدم فتح واتساب مثلًا)، بيرجّع اللعبة
    ويستنى الشاشة الرئيسية قبل ما ندوس على أي زرار."""
    if foreground_pkg() == GAME_PKG:
        return True
    dbg("debug fg: اللعبة مش في المقدمة قبل الخطوة - برجّعها")
    relaunch_game()
    return wait_for_home()


_LAST_POKE = [0.0]


def poke_screen():
    """يمدّ عداد إطفاء الشاشة من غير ما يغيّر أي إعداد في النظام:
    بيبعت زرار وهمي كل ٢٠ ثانية كأن المستخدم لمس الشاشة، فالشاشة متطفيش في نص الشغل.
    مفيش أي إعداد بيتغيّر، فمفيش حاجة محتاجة ترجع لو البوت اتقفل بالقوة."""
    if time.time() - _LAST_POKE[0] < 20:
        return
    _LAST_POKE[0] = time.time()
    try:
        subprocess.run([ADB, "shell", "input", "keyevent", "KEYCODE_WAKEUP"], timeout=10)
    except Exception:
        pass


def relaunch_game():
    """يفتح اللعبة أو يجيبها للمقدمة - الطريقة الوحيدة المسموحة للخروج من شاشة مجهولة"""
    dbg("debug relaunch: إعادة فتح اللعبة")
    subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                    "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
    time.sleep(5)


def ensure_game():
    """يتأكد إن اللعبة في المقدمة، ولو خرجت يفتحها تاني ويستنى الرئيسية"""
    fg = foreground_pkg()
    if fg == GAME_PKG:
        return True
    dbg("debug fg: اللعبة مش في المقدمة: " + str(fg))
    print("اللعبة قفلت - بفتحها تاني")
    subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                    "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
    time.sleep(5)
    return wait_for_home(timeout=120)


def tap_template(screen, tpl_name, threshold=0.85, wait_after=2, scales=SCALES):
    found = find_one(screen, tpl_name, threshold, scales)
    if found is None:
        return False
    x, y, score, s = found
    h, w = template(tpl_name, s).shape
    tap(x + w // 2, y + h // 2)
    time.sleep(wait_after)
    return True


def wait_screen(tpl_name, threshold, tries=3, delay=2, scales=SCALES, tag=""):
    """يستنى شاشة تظهر: يرجع (screen, found_bool)"""
    s = None
    for i in range(tries):
        s = shot()
        b = best_match(s, tpl_name, scales)
        if b:
            dbg("debug %s %s try%d: best=%.3f scale=%.2f at=(%d,%d)"
                % (tag, tpl_name, i + 1, b[0], b[3], b[1], b[2]))
            if b[0] >= threshold:
                return s, True
        else:
            dbg("debug %s %s try%d: مفيش تطابق" % (tag, tpl_name, i + 1))
        time.sleep(delay)
    return s, False


def leave_screen(anchor_full):
    """اطلع من الشاشة الحالية: دوس Back لحد ما الزرار المميز ليها يختفي (بأمان)"""
    for _ in range(3):
        s = shot()
        if find_one(s, anchor_full, 0.75) is None:
            return
        if not game_back(s):
            return
        time.sleep(1)


def close_popups(s):
    """يقفل أي نافذة منبثقة معروفة (مظروف أو عرض ترويجي).
    أمان: بيدوس على علامة X بالظبط - أبدًا على أي زرار تاني في النافذة، وزرار الشراء بعيد عن X."""
    for tpl in ("tpl-close-x.png", "tpl-popup-x.png"):
        found = find_one(s, tpl, 0.85, scales=(1.0, 1.06, 0.94))
        if found:
            x, y, score, sc = found
            h, w = template(tpl, sc).shape
            dbg("debug popup: لقيت %s score=%.2f مركز=(%d,%d)" % (tpl, score, x + w // 2, y + h // 2))
            tap(x + w // 2, y + h // 2)
            return True
    return False


def any_popup(s):
    for tpl in ("tpl-close-x.png", "tpl-popup-x.png"):
        if find_one(s, tpl, 0.85, scales=(1.0,)):
            return True
    return False


def wait_for_home(timeout=180, poll=4):
    """يستنى لحد ما الشاشة الرئيسية تظهر، ويقفل أي نافذة منبثقة في الطريق"""
    deadline = time.time() + timeout
    n = 0
    x_strikes = 0
    while time.time() < deadline:
        n += 1
        poke_screen()
        s = shot()
        if n % 5 == 1:
            # صوّر شاشة الانتظار كل شوية: لو اللعبة وقفت على شاشة تحميل هنشوفها
            try:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                Image.fromarray(s.astype(np.uint8)).save(
                    os.path.join(DEBUG_DIR, "0%d-poll.png" % min(n // 5, 8)))
            except Exception:
                pass
        if foreground_pkg() != GAME_PKG:
            dbg("debug fg: اللعبة مش في المقدمة - بفتحها تاني")
            try:
                os.makedirs(DEBUG_DIR, exist_ok=True)
                Image.fromarray(s.astype(np.uint8)).save(os.path.join(DEBUG_DIR, "09-fg-lost.png"))
            except Exception:
                pass
            subprocess.run([ADB, "shell", "monkey", "-p", GAME_PKG,
                            "-c", "android.intent.category.LAUNCHER", "1"], timeout=20)
            time.sleep(5)
            continue
        if close_popups(s):
            time.sleep(2)
            if any_popup(shot()):
                x_strikes += 1
                if x_strikes >= 3:
                    # علامة X واضحة بس مش بتقفل: جرب سهم اللعبة، ولو مفيش افتح اللعبة من الأول
                    dbg("debug popup: X موجود بس النافذة لسه مفتوحة")
                    if not game_back(shot()):
                        relaunch_game()
                    x_strikes = 0
                    time.sleep(2)
            else:
                x_strikes = 0
            continue
        b = best_match(s, "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if b:
            dbg("debug home poll%d: best=%.3f scale=%.2f at=(%d,%d)" % (n, b[0], b[3], b[1], b[2]))
            if b[0] >= 0.85:
                print("اللعبة فتحت على الشاشة الرئيسية")
                return True
        time.sleep(poll)
    shot("00-timeout.png")
    return False


def return_to_home(timeout=90, poll=2):
    """يرجع للشاشة الرئيسية من أي شاشة داخلية، من غير ما يقفل اللعبة أبدًا.
    الترتيب: منبثقة؟ اقفلها. سهم اللعبة؟ دوس عليه. شاشة مجهولة؟ استنى، وبعد ٤ محاولات افتح اللعبة من الأول."""
    deadline = time.time() + timeout
    strikes = 0
    while time.time() < deadline:
        poke_screen()
        s = shot()
        if foreground_pkg() != GAME_PKG:
            relaunch_game()
            continue
        b = best_match(s, "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if b:
            dbg("debug rth: home best=%.3f scale=%.2f" % (b[0], b[3]))
            if b[0] >= 0.85:
                return True
        if close_popups(s):
            time.sleep(2)
            strikes = 0
            continue
        if game_back(s):
            time.sleep(2)
            strikes = 0
            continue
        strikes += 1
        dbg("debug rth: لا سهم ولا منبثقة (محاولة %d)" % strikes)
        if strikes >= 4:
            relaunch_game()
            return wait_for_home(timeout=120)
        time.sleep(poll)
    shot("19-rth-timeout.png")
    return False


def run_once():
    wake_and_unlock()
    s0 = shot()
    dbg("debug screen: " + screen_size() + " shot-shape=%dx%d" % (s0.shape[1], s0.shape[0]))
    device_info()
    s0 = fix_orientation(s0)
    if _ROTATE:
        dbg("debug screen after-rotate: %dx%d" % (s0.shape[1], s0.shape[0]))
    shot("00-start.png")
    if not wait_for_home():
        print("اللعبة مفتحتش على الشاشة الرئيسية في ٣ دقايق - افتحها واستنى التحميل يخلص وجرب تاني")
        return
    s0 = shot("01-home.png")
    dbg_best(s0, "start", "tpl-close-x.png")
    dbg_best(s0, "start", "tpl-tab-daily.png")

    # 1) قفل نافذة المظروف لو مفتوحة
    if tap_template(s0, "tpl-close-x.png"):
        print("قفلت نافذة المظروف")

    # 2) التسجيل اليومي
    if not ensure_game_ready():
        print("مقدرتش أرجّع اللعبة للمقدمة قبل التسجيل - ابعت debug/log.txt")
        return
    # المصباح بيتدور عليه بالصورة (مش إحداثيات ثابتة) لأن مكانه بيتحرك
    lamp_ok = False
    for attempt in range(3):
        s = shot()
        found = find_one(s, "tpl-lamp.png", 0.80, scales=(1.0, 1.06, 0.94))
        if not found:
            dbg("debug gifts: مصباح الهدايا مش موجود (محاولة %d)" % (attempt + 1))
            break
        x, y, score, sc = found
        h, w = template("tpl-lamp.png", sc).shape
        cx, cy = x + w // 2, y + h // 2
        dbg("debug gifts: المصباح score=%.2f مركز=(%d,%d)" % (score, cx, cy))
        tap(cx, cy)
        time.sleep(4)
        b = best_match(shot(), "tpl-home-tasks.png", scales=(1.0, 1.06, 0.94))
        if not b or b[0] < 0.85:
            lamp_ok = True
            break
        dbg("debug gifts: لسه على الرئيسية بعد الضغط (محاولة %d)" % (attempt + 1))
    if not lamp_ok:
        print("شاشة الهدايا مفتحتش - بعدّي خطوة التسجيل")
    else:
        # تبويب التسجيل بيتدور عليه بقالب النص، ولو مش ظاهر بنسكرول صف التبويبات
        for attempt in range(3):
            s = shot()
            t = find_one(s, "tpl-tab-checkin-txt.png", 0.80, scales=SCALES)
            if t:
                x, y, score, sc = t
                h, w = template("tpl-tab-checkin-txt.png", sc).shape
                cx, cy = x + w // 2, y + h // 2
                dbg("debug checkin-tab: score=%.2f مركز=(%d,%d)" % (score, cx, cy))
                tap(cx, max(cy - 100, 150))
                time.sleep(2)
                break
            dbg("debug checkin-tab: مش ظاهر (محاولة %d) - بسكرول الصف" % (attempt + 1))
            if attempt % 2 == 0:
                swipe(300, 300, 900, 300)
            else:
                swipe(900, 300, 300, 300)
            time.sleep(2)
        s1 = shot("10-gifts.png")
        dbg_best(s1, "gifts", "tpl-checkin.png")
        pos = find_button(s1, "tpl-checkin.png", "tpl-checkin-txt.png",
                          CHECKIN_BAND, min_x=700)
        if pos:
            tap(*pos)
            print("سجّلت الحضور اليومي")
            time.sleep(3)
            shot("15-after-checkin.png")
        else:
            print("زرار التسجيل مش موجود (غالبًا سجلت النهارده)")
    # 2ب) تبويب جوائز الترقية (لو موجود): افتحه واستلم اللي جاهز
    s = shot()
    if close_popups(s):
        time.sleep(2)
        s = shot()
    t = lamp_ok and find_one(s, "tpl-tab-tarqia-txt.png", 0.80, scales=SCALES)
    if t:
        x, y, score, sc = t
        h, w = template("tpl-tab-tarqia-txt.png", sc).shape
        dbg("debug tarqia: tab best=%.2f scale=%.2f at=(%d,%d)" % (score, sc, x, y))
        tap(x + w // 2, max(y + h // 2 - 100, 150))
        time.sleep(3)
        s = shot("18-tarqia.png")
        for _ in range(6):
            pos = find_istalam(s)
            if pos is None:
                if close_popups(s):
                    time.sleep(2)
                    s = shot()
                    continue
                break
            tap(*pos)
            print("استلمت جائزة ترقية")
            time.sleep(3)
            s = shot()
    else:
        dbg("debug tarqia: التبويب مش موجود في شاشة الهدايا")

    if not return_to_home():
        print("مقدرتش أرجع للشاشة الرئيسية بعد التسجيل - ابعت ملفات مجلد debug")
        return
    shot("16-home-again.png")

    # 3) شاشة المهام اليومية (مع إعادة محاولة)
    opened = False
    for attempt in range(2):
        if not ensure_game():
            print("اللعبة مش راضية تفتح - ابعت ملفات مجلد debug")
            return
        if not ensure_game_ready():
            print("مقدرتش أرجّع اللعبة للمقدمة قبل المهام - ابعت debug/log.txt")
            return
        tap(*TASKS_BTN)
        time.sleep(3)
        shot("17-tasks-try%d.png" % (attempt + 1))
        s2, ok = wait_screen("tpl-tab-daily.png", 0.78, tries=2, delay=2, tag="tasks")
        if not ok:
            tap(*DAILY_TAB)
            time.sleep(2)
            s2, ok = wait_screen("tpl-tab-daily.png", 0.78, tries=2, delay=2, tag="tasks-after-tab")
        if ok:
            opened = True
            break
        if not game_back(shot()):
            if not return_to_home():
                print("مقدرتش أرجع للرئيسية قبل المهام - ابعت ملفات مجلد debug")
                return
        time.sleep(2)
    s2 = shot("20-tasks.png")
    dbg_best(s2, "tasks-final", "tpl-tab-daily.png")
    dbg_best(s2, "tasks-final", "tpl-istalam-txt.png")
    if not opened:
        print("مقدرتش أفتح شاشة المهام اليومية - ابعت ملفات مجلد debug")
        return

    # 4) استلام مكافآت المهام الجاهزة (نص إستلام بس - مستحيل يطابق زرار عليه سعر)
    for _ in range(8):
        s = shot()
        pos = find_istalam(s)
        if pos is None:
            if close_popups(s):
                time.sleep(2)
                continue
            break
        tap(*pos)
        print("استلمت مكافأة مهمة")
        time.sleep(3)

    leave_screen("tpl-tab-daily.png")
    print("خلص المهام.")


_EMBEDDED_TEMPLATES = {
    "tpl-back-arrow.png": (
        "iVBORw0KGgoAAAANSUhEUgAAAJ0AAAB4CAAAAADNxK87AAAjBElEQVR4nMV82XYjSZLdNTP3WLAQ"
        "JMFkbrVXdZekM2d09Av6XP2EXnVGL2rtmq7urqnqrOpMJhcQQCAi3M1MDxFYmJU5mjfFOckEQSDi"
        "hu123TxIsD8cJwfh4+9//COfPk6+TB9920HjDzq87yA4+F9y/v+fB704vORTeZ3c86fuQT8lVADw"
        "QQ6n50x2/EXIx08Mchov6HuhuoPZLfz7I1DCQfynFx7Q0XimE3T6Kd2Sw93dcaou5AM68mQDOne4"
        "HZCSD59xwJ1j14XvDkjoBNnpdYP4cHsnVzqg+4gxMWA+oHM1AARywHV/HZD3Su5ucIer7yVNMAc5"
        "GcjJEzj4HhTtYZ2IECCAxcdX/kTjJCeYnoiRHO5mDnfn4VsEosOtOZUOdzd3B/IBHcCjtgHOVk6C"
        "g4hARKSZAaLh1/0VCWBWA4uQZee9/BxE5KMGfbCv8Z+5EMPMDC4QWMqAMLu7OQCYDnbn5nB4MNgA"
        "2p3gA1Y3mpKGBRERmIhNmUBETKCjjwMMdXAI8GxE4705QOQ+6vAg5xEdCGZqcDCTZXUQucHVAbjp"
        "8N1Bdm7mBtDeVN0dMAcYFq6IyMFEzEwEAjHBmY7oiAwgErgdBHeAaMOtqtHRJsnd3M3N4TR4iKma"
        "w80AuJsbfK9Z1w/R7b0FEg5G4yQAmMAEL4oTI8ToE+5gtgO6wZCMHPCsBLiDHCAy00FR1pvD4HDL"
        "KoNY4A53g5ubu5GZjcI3uAF7jcMM4Z6IyImIhMnBg9HF4Ef3cNrHI9qHJQDOdPAIV6XBZRxgUnMQ"
        "w91cNZu7qaoFtsHQ3EafMHcd3qDhbtwAJxsVYgg3NMQ5YjgBB5c42pE7D2ojoaR0wHf6uYM6fNAR"
        "mNndXDxnc1MzIoIZ2YBO4OZu5uYQ2EGzp7JzIGzGKMxkNuIEYGPgpb2U4AALqx2MDqN0h5ug0QZH"
        "aRIxucEsm5O7GoTVzEa1upC7m7m7Q2DuIMDgOireB7cMOqJzcvODL5yGL2b3wTiI+ATa/kPsGIKZ"
        "75VLPERWsrYnCjx83DIO6EDuMHOHATAYCKQY4/PhLgPR3ttIjo7AOL6OnNVMTd2H0D2iY8Y+TB98"
        "2AEYmOEOJyYOak5ipICMnuVOzk4OIocz3GkUiw9pxd3JCAaEvSCMDlcGkO2ITikn1cFK8ondHeSI"
        "0Wn2r0kIbpAo5RmtuwyQuzqxkY+aGW+FAMIxkx1uc18OhNPTHp3BDgGFPFtO6hILgmWDjbp30wEL"
        "fKxXxvAICuKmVEyr6VL/dtdmZ3MzGuLwmOSOiOwkVzjBjcwP6HyMdnRqS8dikNB3RLGoq8hE2ZkG"
        "6yfvesborU/QMbMACNVsOombwpOHADfHk2h8FIeOWPeR/RCagOBHkZ1aOmPIUsTYtdPpfDELpsyd"
        "lhE5p+REEmkMUoa4VwYBUdw5llVZlrS6edg0VBKbGsYM4AfBDV/RMRrBAd2/6TjY3SBgnBzGw7dN"
        "zXZUX1wsKqSOJOekrjmrOfKYjswcfCwyoG6ILGzbbffL+3Zn0VTVnPcFndMB4DF1Yf/6UEY6KOgB"
        "0ZNSTd3AzLA+5cn8Yh6yajY336q7qrtlYAg0jtHdQCBiSnCm3rt+02xutlFKRm9OPAprjGfYZ7VD"
        "ADno81gjhyciO9qd5+wSByOqzxZl7s20T7MSSt53xmQ2uC8xE9QwlGHEBHfLyGl1+/4x8WRCyGYc"
        "QzY6aHY03eE19gl4VOChDPJPyC7siz4mmiyvLtB4KNAnshlFNFsTUoepqTqcXPOQAomJ3FQtabt6"
        "uFsXkzH3srDrU3QDrg9/0mlIOdrdk0OZBAK13KSz6+U89VbU4nnThFggJwtxCPo6VJmqdMi9bpnM"
        "gTi5qFRIe4qB3TTbmKP26PbW50cbBIxOMJ5olk6Ep0pAdkvaaHE+LXO/2bgZknIg3XUIAWPwCBiT"
        "kg1XouwcYSJF/ax7t6Xk4Ci5TWO2c8cQX/boDKfoHCDbR5BPyM4NlrMbhTKcTctAaXX3/iGxE1vK"
        "VJTR6WzKRVHGIGDPamPFBk/GQi6FTUSr+3bbm3lhqRfxU80e0A2gBsujE4wfoBtzCxwEzykZF9PF"
        "ZPJiPonVtGz/+uNWEsq8w8XLc89CJcUiFsLEriDATc3h6mQEgALJy4uHu/tuq6U4u4794aHEPsl/"
        "/tRtfagqT7yCcYIOFIpicnZ5dTapp1NmKu3tX9VzcYZt+Or311FDXRAzE8zdmN3hRASHmI+pSGVx"
        "XlflfZMsRNbB7mgo4vaI/NjsnYpywHMiO4UzFCCGGbieP3t+fTUvpNeUaXHOb/78HvMXL+0+fPd3"
        "y5QKt6EzJAcxj9yHwV1zrxjizHYyrafl242yujlh0CzhILOhS35iVCd/fGJ3pGByJGeXs+tXn7+4"
        "mJJr0/Y7ZE4Q71989229Ss+XkxaiNlY7BArsZipmCvehnAQh2Lo/L85JblbbUAT3ofI56u+oTXoS"
        "jQEABgp6rDZFGl1Iskbnk7PPv/36Re2anAsKsn3//pfV+evm6ot/+xXuG5ZJRZ0MGjFTK6Fm6qZq"
        "BpSqmrI5saBPfHF5/r/v4jSmPhMLOcztiR5hoNO6AADIlCgchOsOcZB2jvLq68+uX76Yedv1zrlX"
        "0z5VX3+eM7+6uoAjEzHKYmi11bISxExhZq7m7Jq7PhmcyZinZ4tQ3O5aZGceHXuQ3YFBgT2VGwAY"
        "STgkDqiysO02sX7+/b/7IhShNyUZ2uFwMXeWOrxP5appvETOHMlt6EXHVpddxOG9E4JI6FNWgkUx"
        "u7p8/T/+8ZGY4dnMaU9rfTyc7aVHCHZI4eqR2Lq+Xn7799+fW3Y1BHbjyjRnhYQyzNsiowhBWYTd"
        "dMyYrmpmPrQnQkRkGmPbZ7fec07F83mgPzY0dGLwQwQeIR484YkXwJ9GY4Ymufz8d787V+3VmQMN"
        "jZRrNvWUwsw0xkJ6xKAJcFNVzZqSqQ6lJargFEIIUWLKuy4F1VV79ZmnX7RNRkym6vQE0dCmP/WK"
        "D6MxgdRs+sXvv1xSZ+rEwmNUImJ3NXNiihwoGoKB9nWJm2rK2cw946x0CjEIUZHanky7h1/fvf6s"
        "vmqa3hAFI1XwRF4fOizgPmp2X58YcrLzb75/zh4dAMFUzV3N1B0cfdsVQjA4m3I0AjOLuKqRu5pm"
        "zU69UyiKKCICRSYPD/d/e7PYQMd2mG2f+Y+aPbw+CsufaNbVUmez168mGSM3Z8RMRsny0Huqqauz"
        "ELLGoHAiFnH1qKmLfUo9aZdAEouyEOZKwk6F/NdffpnW2rTK6nBIPqj0iI4+8BF/oln3zKYW53P0"
        "HoewSQEEFQJUs6pS6TkbRfGcKA5MA7FxVWQt+9z3veZdAqnmVEQJVUHWcl1TfvdQBoVAFRA6TRGH"
        "xPqhBxPCkG8dILgRsYFYs4EZMCNiqBoFMpVePYScCZ4NIPWspu5mBg7EHLTok2Xu3LMlTQXHECVm"
        "L0vNtGoSjXZM9BtG1/ERn0VwDLQWACBEz9nVSARwOIkwIszc3CwndetL8twrJtx3cFVzN4OSO8cQ"
        "JCSeFqZ9nzNyUC6lDtmsup7c/7yJzHxohEfbwrFm+o1mKRx/oYEp0CbFQAVApqk1sFBOGUwO96Zz"
        "ZuSUyKVr3cxsUO9oPBw4SNYe7u4K81SVVe67MJtM8k3ucwhDPfApuv4pvnBkQYg9aUv57eO1OWC5"
        "3z2833hBWbsWMUAJbQ6RCEyeMgEkgpwMLGSu7sxSUdOSGdjULBO0L0Nd5l3CS7zdWh3cMnjf7I/V"
        "/mBY9LRtZffwBKwZ0PztZhEEm19+fne3Wml9XrN3TQ8yZVEPZMZFSSkLGYVApgiBSQSmzkUZuZQQ"
        "+y4nJSc185IF0YqzdrPuLIsNfNq/5DhB5+Yc0a/e/Pn8dbH+6R/+8w+3PeaXL756WczTtssZMZJZ"
        "32ftO3a33KvDHRxiKKaTUiz33S6WIYQYpQUNtHCCR3CAnfe+6rswrjCc2Bd+6xIA/Em8MwAktPlx"
        "fv1c3v3xv/7hxy3Fpkmvry4Xse2SclFC067ZdWqWNXXdLqWUspksxLgI2qeMnKQIUnDo+t6GDEzM"
        "gUIsgsj7JheBn+B4mm2fojv9lUAi7dvJF5/Jn/7yy5rmkUvd9PHyi3NP2TkWmnPfNru+3e0Se9vs"
        "dm2zbVvtt2apjjEYrGk1hMCliCQ3uOUkQYSlKCStN8ryG5fwfYv4FB2e2B3BKPDu7T9ent1uvV4W"
        "0Vzl7f9x6TipOokQEVVR+67TKH1q293mcb1ruz5tQj2ZVIVwQd6nEIXLmC0xFJYJQhYr2r5/SEkC"
        "fnN83BBPMxmzgaW2zQ/hX0soJhSC5lj+dP/LD1Pt+6QZi3lR1pOyiKEStbqepr7dbnbtatNum8ei"
        "nk5iKIqcNacQQlnlXqh3mBEh8WSxXK6yZfqXBRQ6RTf0JEVl6Z0Wz3celQWoqve33c+63aVsic4X"
        "ZX22WJxdLK/K1BbCkUKsu/5i1zyum75pVxTOKmKGmhpCICZWhwLIYsXi2WNqPqbbj3kxPfHZQbxS"
        "eX/zP399WCWSwCJUoXu/eWzNyeVRinIynS+uX392xSAnM5cylBNN7fZxvWna3ldVPamF3DSFmoNz"
        "zubuYM88vW5635n8BsfHABKfonMCkbFE5H/6EeYiwbN2VYXeuRBCkMdNCGsO5cWrn158sQTE3Bki"
        "O49S1LP142PbNU3ddWUIbIm59CChTwajSFmq69y1vT3BMXKvo4RODpan8S4wqUlZ5iYVpDYsLREb"
        "xRkLErEXzOg39/eP79+X05wjiIUZ4D5nmVXzRdPcbdpNmCzOqmDWegxEmgCEMvdcL3bzku1JubQn"
        "Xf1DvyV+UkH5sH4bKM5ZtOvdAObsbiLMZhlVzeSdNL67w59pcTGPMI6kVaDsijAJ9Wy6fnxouqTn"
        "E2EoiwSzbO4c3by6fnx7m8iehDx6umh+AHeqWeGBuFIlgJMjuLtDfVh2BMUId4LH+dTJ7v5w87tv"
        "Z1Xa8py2HCexa5qdOlXlolvd3m+7ZjGtarZMoY5916fdZN41k88mzW1PGUJMQ7YdVhYG9kxgwwqb"
        "E0HCaejhY3NO7vv60AgYGAgGdKAKCZ7tkavAFDR3YkRFFEtJzQlcLqS43d7t5mc6KQKZUyQkNev6"
        "4vrz7V278mC/9dtTOwQR6Elg9OOfCUTjqjAdvHn/9wG5RH2z3aTnSF5HdlCoXLpdTqntM+oLrFbN"
        "dnt5KZISiRTQlJpNnn73r7q7W5JT/uTkwkf6B3ii2d9kknHB05+8NZzFnWHb+5u2DkUnZ2euFCJI"
        "xDvrus0OYiJd27RGoYaYOTgrrHmk5Tf/5o9/3vi+1XoSbweOalAsf6DZD7D5yTdPZUc+tgV5l+Ob"
        "+bRD5gD3GIjJ3SbI221vpt7nnLt+OS8sZwg0lHKzqqeTL1//mIt99b4/61DfjRziHt1T7KfYnvSY"
        "HxT8AysUvX23uFRPNq1ALAEwRVEV4e12Zcxl0Ptm2768CMzCKVE9/+XnRF8VL/622hPB9NsU63AQ"
        "C4XwCc0eCSwc9HvAul+Li075duq1N82LS4TAHCxWaOmyLqxboT4rtpvuzglnRRE8ZSvn8/6PuJmI"
        "4JBrx3WF/freoF4wSwifsrsPukunjyVCid6ubmYVHh+qOYrIRBIqNKmaXEN+3YZyPp23XfPWsSw5"
        "l31K1fWzn354WLbGhzPS0Sd87xjOLCGKf9rujiXrCQ3ztGx0st2qMemah/OShYkpEMrcUXgWypum"
        "k8tn7e4xraZn0ByrnKrld/nNX94VKeCpKZ2sWRMcRCIB+gnO/YNKeh9dxjZlfFeVonbrXQl7fDuD"
        "MAIL4SJuOo4XoJubzexq5o8raN+7VVPtfPZlt3q/PhM+dKlPiBwexEHEzL/pek4l9/8uwTRXYrrr"
        "QpDb9LIqgwiJBE85J6XpZb/drubXi6tVQ/22KELhpnK1/jPlj9Z3xyEIcoCYsn063vk/95chNgFc"
        "2O4ul5erVYxFnZlFjENRaPawUH23ojCdl+tWKJYkddtamJ8VxnQgGMFP2sR9LcUsTPYJzdJT7moP"
        "ar9iAAPgHHrnuPvp4ndfr/9yk+ulNj7nVFEvBWlZS7favAdeVSzVvHI3mVjqyovpppkGYj5OUB0W"
        "PgkEVXAIwsz8yfHFU9l/qtBmOFFaN+Hy8+dxt9lld4BilBCEPUwvn8388eah50AwIwlV0J7OllP6"
        "Z+xmcAlhqNmn7O4jMOkkzAzDWhQcOYFDOWvzan1bnAVFIITglrPwJdS79eNsAtulWMVARWdy/qrZ"
        "+n5SkPAB9eQOIQlMnlP+Z/LsSRx3EPmeTR1ZIXcQ2HMHlbMXodk9vptOPCPCuRDSPhczadfb23ox"
        "LVLKHkzqrrXy2eu7nRq7f1Qn7sQhxiBkKX16MPV00BKH0H4c9yEigAjaK5eL5y9m/d19l1J2M4Sy"
        "iki9FZeXsrlbWxGR27bLUtWxXDybZnUf0Ll/EPccJDFGgZPlT0bjUwliL7In5+FDueNE9XJ5t3vc"
        "lE5uauCiaHfZ4vRycr9dt7MKTU/CIdYUZFZYjvtT/ZYWIwkxAA7tPyG7UTAjaz2szg3/H2XKDDMn"
        "YrLc0/nzC27WrcFMLTtF8b5NcXExyau1VRXnftfsLAi4mkRXG074G3hEHEJgcsvpU+iefv6gypOJ"
        "yyFfm0MCI7daL59N87aFAG45GQchM0yWF7x57KUKcG23vQ3cL2f7eCgDWESYTHOf/QQdnRz4pN0d"
        "Pw4MXEcsAswwXZ6haZ0d5JaVQhCCFZfLcvewtRCF3Po2q3G5XEo6pMYPGB+SwATXnFqqPo3uFBpA"
        "fAgBe8GZEbk6x6qKEZlnM9o2ijwOyonAcpLFRdk/bpKHCCdXBcfZsytOvr/nD9CJiJCrWc7F+alX"
        "0PEzxy8d6xz/baFIcHWWWFZ923OBts1q5Bw4uED7zGVdS263DUvRGINiLEo/OxP1/ZD2kxMOXCi5"
        "qqnG2Ud99sRWh4aMYAAbyE/yYubC1JxiVcbQJ+UCqTPPw2oymF09eZxU3vXOwsahpN5iHXZT3ufW"
        "J7WQExOLEMxVFfMrHqZx9mMugyMxH/VsTgwmNRHN7CoxMEiEvbM6auZ6fj4LbsRFHXJiye45qYMl"
        "FmI9XSzDzmZTycbVzP76v97w+XJGSgQ3NYioGokIE8xCVZaBVbOply++CWN7CJA7jXl4mLM0dyIS"
        "GqaEQRiGV8ndicksiOdMVTmpAsxZirKQ0ZOHSCNsrihr6U0ijKJI+/ZX/XKCyCcSO6ZHIhGRIYll"
        "WlwtwxDBBpOTYdB8nFxgI8AZlsAk7iTDEJb5cKIZt5s8nZWViMAcEutKVPdfJ8BdzVkYOTucg6TN"
        "7S/5uXEeZlAHYMRwAwHMJMwgWE5m9YvLKvAhdhiTqCk5w5IFEYFp7o3dPZha4GFWzEHE5FzSquHJ"
        "oiwn0wrJQGVdUVbAVdmJmdksWayC6uDdout3P60WPl87HdZoicjNQCQMiUFEcu6TxMXryxiO0V+I"
        "4WpMYuM8k+WUs9ch+fCeD7PtNMzfs3ZptjiXYno275OqhCpS1nFoZohBmrUuw1AOqru26/vmL/Hi"
        "RsMx0tE45EBCIQZm8tR5NVkui32ePZATTDFKUmHLqk6hLqM1aVAUMYiMGERQt7ZLxfnVRQ6T6SRl"
        "y0RFwcM0+3A1ELn6cEW4u+Wu7bPe1PcPuRiZGjrGLBKREEDa9ylMrq6n1h/tjtwAYQphGJMw53K+"
        "XL44++EPnTuRgeEgGpKBwtodXX72um54WroBblxOiEGmOhbgYjCnEGLgnBCoe1z35Ju3q52Ve/pz"
        "2NxAYBEWgUP7XY9yfn0V1U58djBlQkpdt9N6tri4ev7y2efz//jjLudAe+8igruqUNtffvbNa3WZ"
        "YJuECVxOEQP6vO8vxwTDRSU5oZDd7V0XyLatMY/pclhiI4ZIEGHPlrvOirPzyzkQAmOoRpycfMjg"
        "2Ulk+cWXX7y8uqiX/Pr6YUVhGIYfxtFMFRTK+vPvvz1/aMuZP2YiIqlmHtk17ys3EiaCopyE3FNB"
        "67c3jRSizuEkYQ+3IUGESTX3nRZnV5dTMUgYRqCH8XE1aE4aJ/N6/vLLrz87L9i9m7/6673a4F1m"
        "7nBVC1LNz7/9/UvbFovzuDV1ApcTL5CzGgvDzBksUKV6GtrEku9/fbsLkwAOtM8V5G5ELCzCzHBN"
        "bYrzFy+XhVJGGKx9FDLcuhbTF19893J+fjETTVlteo4cAnzY/GJObilnpZffffP9xd0vWiwm645A"
        "ICmUNRlsMBQnEXLApSpyKpC71UN7VnMKleqxT3QAY7IgIs8p1FcvznKSvgs8ZAcwmLpOneeLL777"
        "5vvngOTOnGKYXcxlR+yBHXA3zdmK+fT82+9fnVujs/OpQClnMSlM3JJyYDJzcpCEnKSSrARvbu87"
        "DsQirAcmwN1YQhARBsxzsuLs2XIee5XdQwgjIctUaN/11bMvf//Nq+Usug/uyV5/9v37P6/qCcHJ"
        "ia3rsHj97WfPrq8m67/+LXzzOmyy5EaLUEZY763OppG6TKKm03qznVzQI1WW3v3wN5+FhEDjmoAP"
        "2z24LhnEZFlzswvPvv7qgpre7fEmQEp2U3XfJZpXz7787ruXizInImciB7x+9bt3+Y5CrwkcY1mG"
        "2fNvvvvyojd9uFlfzSvtYCk5sYhlTYlCITmrM4glmkqAlxfdu7/dtRwFA3WNsccjKuKwT8ct922u"
        "Fi9fLMqcTVe360ASgynUrNOL69dfvn52XosNm5+GcF6cf9Vev19vH7c7i5PZYrG8un55eV6+39iW"
        "5jPqzJBahBjZUtd2ECaoqrNYICrKQEXt0r/7tScGhUAg3m/GEJdCXJkFmrquqy6fX0/JiXzzTw8W"
        "CrasqhRQ1y+//vqrZU3wdGQmQVZ+Ofvq/mG12iblarZYLpeLubAS7VqZXk7R9tZ3iCFA+67tKQZx"
        "y0oiWZikOjufyfrx5i9vNi4iLGJDDDMQCaTmRBJIte96mV2/XE4KWLe7+zVNQq05KUJdls9ePHv1"
        "6qpCzlkluO8rm0yz+mq3bVoFnIqqnlTizbZVzTxdXFZt01pSAdz6PmWLVSTL6sQskbOV55fTfPvT"
        "zz/eJQ5y3JnjAIsM4/IirimrnF9dnNXs1jf3t7tqEiKSUzlfLhZffj6ZzkIyVaP97jUHoB7CbHKu"
        "xEJQV9PctNtNWwgm8azQZtOSMWBJ2zZDqjogZxdmQxlUy2oR7n/94ed3HReRDzP0DmIJQZgpgKzf"
        "dR4nL6/mBczydnXzWF+dB5NZiPPli2cXr5YEcs2QSH5oLQimALkEJgI4p3bX931vQT2WZUztapOE"
        "g7t2fZtI4qSklIxCQNJYUpjGsnv/5q/vdhTLUmBDXevEJBKDMDmgXdP6ZHL5chEFlpqH+1VevpqF"
        "brK8WFxcXV9M6wB1c4bIye5TBxOZO7FpSjnnLiVV8Jx3uYpsu22jzMHUc+46K2IsJaeMEMWVKcTS"
        "WO/fvHm35qIoIxymA70pLBJEyM21b3apml5dXVQcyHb3d1utnj0rQ3n+1aur88WsEk0OgsBJbb/S"
        "4XCEYa+IWmrbdWsGZpIwidyVrF3TaBCBwzOygmMhlpOJCFukTJOQmoef//LmoZ9XEmRckfCxJmGC"
        "m1nXdV4uLp+dF8Sku9X9Rqfz80rC19e/f3kxKRnwTEQMd1UN4bg3yV3N3TW3OXUNWCQSs5kES327"
        "ywjM5m48Fmmeu4xQEFDGVqJu3vzTn//0vuUQRYjICUxEHIMIyGzYmRMm8+XVeU2uqV3dPub67GKa"
        "U/j75ZdnpZAqwPvCgcdREoBAyFnNtO/aHkgOhKomtWxA03RZjaAubkxDqRG0SxZi9GxBrJDmzR/+"
        "95u7rqqHkT5xdyKCSBQxdbOsqigunl2fBTh52tzeNNXF9SXtcvi76XlwmDnxOP9DgsNijwO+a800"
        "dV2nCLFwKeoCvVnWtmkyMJBOw5qgESynpO4AhVDEytc//ff/8qdHr8+mPtAibAAFioHJCe65z07V"
        "4vrZRZEtYHP//r6R2eKs2m13lPlgYoe9Kw7AzVU1m/muM1M1c3KZ1Q6GaUqqq91+DncgQkHu+wYr"
        "xKIoiop373/4w3/78QH1fFoEH+ocJnAZmNVBlPu2y2Fy9eJqGjxLvf3xp1s6f3l9Vurjm3XQbOO6"
        "lx12tQwbpyxnTdl9vR3CehByNzPrU5+S5XUn46YEGtoa0ED7SCjLqoiibfunH37+45smltNpITJQ"
        "icxCxByZs6p1u47idHm9nAnUdXV3t06z86uLkLZ395uQ9zT6ENx8SM9t58iWNZt5bwwm5hiE0WlO"
        "fer6rGrsx40uJ2wDSYhlJfnhbnf7Dz+mdapCVUchAEzEgYIgZRFx7btuh8X54mpRwsip+eW+ryaL"
        "5RRd+/iw7UJ1qKBHpbo5Yf1AULNsrl6fOcAcggTZtcOkKnhcjh/v64TnosDo8yZtbn65u/nHh0A8"
        "KasIMxKAOQhLMDM15K7rUZbPr2ZnJRtZbw9vNpNqvlzObPtw+/4xh+ZQn9qoWnN3LIYdyzZ27A5Y"
        "VqPHR8+pz2YYl+R/wyLBk7a7XbNZv393t861xKKMwVVN9hU6gYucs6acuSrPXi5ChDn69fZ27cX5"
        "8nyKdnV3/7jz8J8Ohq0Jhy3Nk8oc426YrEPEgwvWDdTMAOLDhsbTpTMAsLR9fFw3bdt1vqydB+tk"
        "EqEgzAxkimib3iD1+fn5ZWFupmlzd9tUs4vlosztw/v7dWcI/+FQMOSMcSsqedPSqGnDxTwPg+JO"
        "UB2UOC5gHtYhn3D7uds1nVKsZmUZhn2yCJGZKQoDpgrkrs9S1GeXl/MK5pa2j6v1KlxfTc9iWt/f"
        "3W9bJdDfH27cMsbtyvChYXaADEVwdR+IGOFDhnNi/yi6wUukqGdnpeogawpRFCwDW62WU28ymc/n"
        "i3lFmlP3eHu7lfLiq4sQ+oeb96ttUgyz2jzyrcHHKXnzWbWn/wnb3bDGvGf2oG7qpiz+Uc0qxRiE"
        "QlEGoiHtEIfI2Rgwy5otb1NRzxaL+aQqJKfcPN7erPjq9fWi8Pbx5u19k5wICM/GTWr7ex6e4ODj"
        "JQnAjAfCg8b+yM0smznzkbg89Qz1OBSZnLSIw18JzEHdVLNaJpcwny/m87oQ0qbdrR9XqZ6/eLGg"
        "tl/fvb/bZmMyolAPOYiwHzwZN6T5AV2MA1532j9uYH8PB1zHCWIngdvoBSwBTCPfyCFp6lNWU54v"
        "FufTIgQ2zqvH7Wrj8+XVXBpKm/v3D1tlZocjjJ0xQO7jJBc57XfkDyF0fPDA4bEKA+1yusP85AcV"
        "nJI7JMbARCAengTg4n3X9QkUpHp9VUwjO3Ky5t1D3/LixfOZbxpN67uHbc/MrE4caqLhIQukOi7q"
        "gGicuSUigGl4JAGBkfPoFacOO2TnQ+QLFA0OYRJiwHUsh7thyqeaL6bzqyIhE3nebFa3Ozm7en4R"
        "+p3j5rFfbzs4wOSgUAybOAeuh4lHdEfq6jBNRT6icyPzD/ZrnqDjYS8q7U8z8m267eGhiNPz88WE"
        "VMjzrtk+PnRxXl0+u6hz2+n2/tETAjGzsBsCgP0+ZeL92DQGgnusE+mknmIAyk6A08l41Ok+P9o/"
        "g4PGWseyanbtNNbFpK6ndU2dV8iPd/fbvovLi2paNFtt7lb3tz3BfXiQh2Ubdphg5KHHE/PwNAMi"
        "MBP5QFOZq8Hcx+d6HFcaHPt9icM/HWtzcoeQppyTmjmoqCbT+bQuhF2s69b3qx3q89mzs0j9tmm3"
        "t+/vOwSRoRaDk4dRAcc1xEElQy3GPFQVNNCdpDy4tGIfcA7Fzd5jAdfx+RoK7y2nrEZScJxXoarr"
        "ki13edc1600Oi8l8NmEYwuXzYLtVW0ViGvbEkxACj+jI9yt1NFKWJMzMRCJMRG6Zhgd5uCnt48ne"
        "2j6oBAakDu97y9lYQi3l9ZRCUbBZ6tv1drPqinpxNp3FXedhulwuou98Ubh7VnUiju7/F4E7ZO9Q"
        "AexWAAAAAElFTkSuQmCC"
    ),
    "tpl-checkin-txt.png": (
        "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"
        "/T/xWFiNKZp7EwAAAABJRU5ErkJggg=="
    ),
    "tpl-checkin.png": (
        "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"
    ),
    "tpl-close-x.png": (
        "iVBORw0KGgoAAAANSUhEUgAAAF0AAABjCAIAAAB2Y5tJAAABCGlDQ1BJQ0MgUHJvZmlsZQAAeJxj"
        "YGA8wQAELAYMDLl5JUVB7k4KEZFRCuwPGBiBEAwSk4sLGHADoKpv1yBqL+viUYcLcKakFicD6Q9A"
        "rFIEtBxopAiQLZIOYWuA2EkQtg2IXV5SUAJkB4DYRSFBzkB2CpCtkY7ETkJiJxcUgdT3ANk2uTml"
        "yQh3M/Ck5oUGA2kOIJZhKGYIYnBncAL5H6IkfxEDg8VXBgbmCQixpJkMDNtbGRgkbiHEVBYwMPC3"
        "MDBsO48QQ4RJQWJRIliIBYiZ0tIYGD4tZ2DgjWRgEL7AwMAVDQsIHG5TALvNnSEfCNMZchhSgSKe"
        "DHkMyQx6QJYRgwGDIYMZAKbWPz9HbOBQAAAt8klEQVR4nJ29WZMkSXIm9qmauceRd9ZdfaC7Z6Zn"
        "dkBAOCJLkf0R5AOf+Bf4zH9IoayQsrICcAEMZtAzgz6qqruurMozItzdVD8+qLlHZFY1FkJ7KMmM"
        "DD9MTU31009VreQ//vaLnFVEzMwdZlZKIQn4utssFgs4+75v2/bk9Ohwb7/NzWD+ww8/LBaL5XJ+"
        "enqcUkopqaoo3l9cfvfDM1X93d/8Nc3NCYAqIqKqIpIEAOAspZRS+r7fbDp374bOCEgjSUXYNE3f"
        "dX3fl1LMjDsjiQIAIEKRBAAqcef4i4gkUETqcwnVegmgJP3W/cRA9xK/ACAFQD4+PozLSJqZGTeb"
        "jQhFmdd6eHwAl+vry+Vy/9GjB3vzhQCrddd1XSnl9PS4bVtNQlECEFkul/fv31+tViICqf9QBTuD"
        "pIqklEVT1w9O6fp+MwyaU9uIOc3KMAxdNwzDQC/uTpc6RcCMqgpxujo8Ne2snalq6btSBgVTVogC"
        "nJ7o7vFcEZA0gKCQ9edxxHfABCA/vH9K0t1JcXcq3X2Wk4FnZ2fzxazvBk2SkqgqSYiISEoihEJU"
        "6uzjDdq2vX96sprPADAkI0JARMSpKgIIYopcDZuzqysvVM25SRAnWcqw2WxWqxUpSVTiiipRjUmK"
        "CCiS0v7RyeLgcDZbZE39ZrW5vri+OrdSkEQU4hCp8jGYiIAeqkbSQYKkh0TurFzWxJubGzNrmmax"
        "WOScDZYgfd9vupvl3owopfS5kfmiEQdAwEUIocOM1kgjBFUgJNnOmqY9jCXSJABUZVR2EF76YbPp"
        "r65v1qWnQFQIE/jQD6u+N1pxJ0wAJ5ImoG4PxGSVEAcwmzWPHj/YPzyezZcC9OvVatF23dUwFJJ0"
        "xqpUvQVEJCRB32rHLU2p+kKS8n/87/9LXCOEg+P1FJFR/YRkN5iZDYORdC9mdJ82uaRYAQFQN3O8"
        "UnwuuW4CEdGEamuQfFQoAPFXdzcxUON13Z2kO9zjvZ2kOAG4gBRnVQAAQpCMjTJtHHcfhqHv+/GH"
        "AsCN8YW4P8lQbS9GEswA8qa7IQmogiJi9JhbbKsymLsPTjOzwulGoZrTrEpooooIDQo4oEnhkgnT"
        "Uu1XSrI7lKBKwi3rYyDMQ8QhFHOXkBSMJMwBOJTipJBWFWrcArGu8WtS9ZTatg0jUIr3fd913Waz"
        "Ceu7e+E0B3fPm/UVpBGRJLlpmklHShkGQynF3YfiYaPMjMVoLi4y2rNpjMZEARdJQhdJgG+VQkcP"
        "gWpjXLArl1A6JQxEqAfFJ7lw60igCfiIXOJBGDcOkkrSrFlSmEVXhSpEWLrSdwNV3D00FFCARocg"
        "DzdrySWnVlsFPIka3d2HvnRDeChzhxJingazrkfXoRgHE2fs99tGy1S3HkjqPkdKefIROkpKxJ0a"
        "9qJ+HyA1nIWGlXUPLZBRgiE1YlfTdlRGRTRDxaFp3spsJk2GgaoQzGaztm3n8/n6eu123VuAkq2J"
        "CYHmmzdXOku5bdYpaU6pydAs2nQDSynuYO8wK5teB8+l7BH7KvOmWbazmWirkrboAAAaFVUFXEWS"
        "qBI5SUqaoJD6eM0550xSs0huuCsXwgcPVSmlOIs4ATVysNj/CmCAuzuhJAe/pTK92wDdFNu4d+ZX"
        "N6uVkG1rWbVp3V2bLCLzvbnkdHNzs1l3pbiEgwVE4O4ZxdzZbXpmNcFsuZfamSgGow8u5ugG7cps"
        "6OfOueGgaQ4Ee5rmqsuU2qSKmG8dba6CSqJJNYGtSs5ZIRAKQUGTcm4bAKKqTZ7kUvdLNjcD0Pe9"
        "e4nPjd6ZmUOoFBR6MYOKGc3MphdQKeCqty7rxvzGy5K4Ktah7yz3g/ssuzM1WXNOKYWOrFe9mYX/"
        "jtvkhw/vry9X51eXPSCzRvYykfrBxEXM7WaTbzaLYXjYzk/b9mg2T2ZiRYqrW+mGEobQGViDsL6C"
        "jnhJZNEsSJAmqwiFFJEk2qQ8zaTqv1AomPyIlbCgLlRKcXTmDsaqhlxExGJnFZKUpBSEm2tEW9XD"
        "pnVNg+r7fn3W9W+GoZs3vpy7JEmEysHRvqZk5arbDKUUABQAyJ9++Zl31nXDdTecr9cb98FdXNgN"
        "uuna1eYE6aRdnqgsS2nKCuZmRvNpW7u7EC5hTUnZ2aUURymqSaUMFBHAlUiSB3WFb+8RPp7158Af"
        "RjfExNXJwemEgw6lwCz+BAfCAdAcWtdcRFxEelXVNukJkFMzk/Te7GLVGYTzRppM87ZtDw/3L3jl"
        "LFYYNjvv3T/MkrvB+7fnw2Zl7jSKuW662ao/GPgw62luGjMvZT0M7u7usewAFBV9FJiqirJMGk04"
        "IWASmFkPSH0oVEp2F4b78HGVXKjTxe4odHNSIDQKijspUBnMAmpxNLwjwKnKAoB0CjAg/FDO+bDR"
        "vdy2/Sb1dsV1TxDJYCmn5d6i7/vig3GgQ0Tyy9evcjO7XnXXN/1AiKRkA1abdjOcGO41syNHWnd9"
        "KaWUcAskRDR8C1WF5mGxnKRnTbE1hE4InFmrViCCALqSRajYuhjUjT0aYIODg5EjkA+87qA7DB6w"
        "cAJTBo+4A0TF3cQoJsCNZjpoSum0yU3KUvqLdb8Bk8yoKqLLvYWDXfcOIqTmNz++0XY2UIdCJWwo"
        "sumam+6Ecg96aORgXTF3t1vgutpJ0gEBKQIlHCIO0OJb5hDR4iYiTogQZIqvOJOIAEpAvLrdqjZV"
        "QgUyRX/G+B5BcSjpBOgCSEA9QcXrYEXzsYQhay8QoRoTcZDEqVL8/aofVAlNrbRtnttsPp/3m6E4"
        "88Xrq3xg0raiLd18s8mr9bK346Y5kISuH4bBbWsyxtWNNwC1/qCQmE+hCyRDCTconSLMgeU87kBS"
        "SLi6ElonT0qYJnWaAz56h5SSjRvHKB5SBumsEYMqaYztIxHjgFs8QlQDRBRLZimlo+V88NL3w/U6"
        "DUmZJLV51rZ7e3u0m6F0GSvTvUTkwLK6HmaDPWya5WClFO+GCB9CFoKkqqC7e2UnnHV/EIgIKJwI"
        "vQIxEUKKuxKiFIAR5goc4tXohLIgQQu96kWsO7QfDKjmlxBICjHG392dkAkqjO8z2p2QUFzoBITm"
        "FGjfH6p4avpNV5JIk82Ykhzs7202PdZdzto0zawXYSE7a4ayb7JU5MGHoRQrwfiQBGQbpklV2ngP"
        "ERhY7ahIvFBKqr5VNMKFkigUR5jtcBzcUiUFZTe6GTcEx7BAtgaoRsOgKulQoddocLoDZfebIiJw"
        "kuBgGWgDiDmsL10/ICXJ0rRtzrlpmpzmbZq1SlrpcNMduByJaPFSrJRijIlWEsTdhTZC+Goua8Tj"
        "lASVwP0EUMx19A4gEwSEo1oigCLi9eftBMadWm8e4VU4/xpkS7UdsUNCtnC4w1i5MB+3+c59dqJE"
        "o/tAUtEcJS3um3XPttUmi+psNusXlqXJRheKFLfVeiF5VlD6AqPxljWp8bgmVg0lAKg4qRCo7Cww"
        "oAxbq6hRvJHKGtgw3PO436anJIhNMdQ0C4TLrVHlZON8ZEvq5aLg9lWlqi1kV/tI1djMYsVFbaF5"
        "USjssFxIm6CYzeebYllmDQCUIZWSzGfwZPQS0FIoEHcRYRBt1ADyW/QWHgcOIFMAqaQjhfTgzKqr"
        "2WUWY5GBGlxX5XcbF3n3y2Ye+7TOcVIWH+03truy6hRGGamMVr0+ctpiRohZ9twqm0IfHObMWO7N"
        "82ye0SQAHEoeyiyl1BPmwSsgbLsIt9aLIom06Q3qK6oq3TEKcWIDhEHliCCcZqx1AQEoGcxDtRSM"
        "uVAk+Jqwz6CKswKZ6aGjS65mrvJMgAI28rgOKqQqfWWt4vPQR6KoJstZlk1amw3FdOY5Nc1snjUl"
        "EcFgjdmcCnihG1hnEDTermaOMwcgKpUlc3DUFB2/KSJGE1EInR7GW3fZFsCCrB1VaFzVyR4HByic"
        "0Nr0txDltEFE4i3cKaLjquwyRAKOTkwFGrQf4a5Mc6IfuqEkAITRS9acSFrpZRhaiHgl5bAdVUIk"
        "7m4FVuuQJbk7RIkK89JIhu46lzs/3Pl198vApAihceSoMqOqxoViYZwnyyqh1MKdm9dFFXhwWZOJ"
        "gpIUogG0OK0oIYSTWbKgAE4tnqiwrYjHd9TpAbHaI6deNwNEjJMDqGbOnSIUj79UxnearU6EMjDS"
        "nw6RiaABAKqDIuo+ooNRKLFjSDgcUAddgpcRSDApI64b/V14sSThH6pvEEKMop5NlQ5zEXEvjpxD"
        "kEJqnR9xSzF0l5WoLgkVWSKYXRIoFSEIlSpwumSFQkkhPU2RQw3qRjQIv7XOrDZocrPTjohLbLyw"
        "2iOBS1DOGnZDBGTJKW1feCtNhH1Io26SdKcQKez/zjSDqo9osBq8WKvqUhXi2zUkxn0+Sj3UK9yh"
        "iCggdNH64CRJhFuvBChdVQn1ioNqTBRUZjAw4fKmpYmIiKBDQ3EMdGdQCuM+ioiaQYaNLIhgS5F6"
        "+JC4XBDbnXlarduJpKyqPt6GgWJDU2vCFLENpo2qqtTqFJ0cSE9CqYaaqBwVaVlVzTI1QZIyIVJd"
        "6u4J4qKoHr2aAhExukTIfSsBQog4YfSBbhACLnR4wO4CiopIgoMeItM0qXnVl5EwUt1qUbgnL2Qz"
        "WVUlIMiq8MiTgXdQNsZIjhwxtUjgfQCR3XKIgbOTw9/+7m+bRbNaXW9uVkO39m7oV/1wuV6dX5t7"
        "cskiSZlFSbXqSyJg2j4xdpntmChAXYSkAQ4ZCDapWc7aec5tkpTyPMuimc1mw1X347fPy9qSIwOG"
        "yuXUSDJsHITcJjAjLpgIgnHTAEAWkTTuxq0IReDh+bXGJdy++rSnCBpoisN7x//z//a/Hj46enn2"
        "8s3rl9fvL9ZXlxdv3r/9/qcf/nhjK3oXaSWFuo7+VSGF1U/ruIA7DHg4ZjrgVVNorWKZjp+e7J/s"
        "Lw4W7Xy+OFwenBwc7B2+++Htyx9flU3NpaQpcBG54+m2E4G6VISjqgGmYqoZt4YSagh4y933ZDWZ"
        "slVNAECCmHs3DK/fvVx8cfjp335xf/PQSu+l9013/uzVn//uD3/4z7//4Z9/KJGZpRhcI9MsFVUA"
        "cMfuBCqEDdEAA1HoQ8Ljr548+c0Xh09O2r2ZZqW4qkpuzq+v352/G4ZOwKw64doIwQLz3vKAWj25"
        "iIzUp0otuqCq5rCRWzdRI13sKDimdx2dQRUNq2Nm6fuzd28f+6enDx8udAkOgKGUh4/3Dvbby9fn"
        "r56/Gq4HMw6kcspqjPsZkaVGxaSoLs9AozvUQGu02Wvvff7o6W8+zUdzaZXiZubucLl+fXV1dUXb"
        "9RI7FNeIHm9hl1h2iriAFXWEJEQkqyp0i8fDA/vkIyMYxoSdIjG048rdRLz03bu3b64vL6AFWEN6"
        "cIB3uhg++eXjT756/O0fT15992Ywd0MSNWcWFUxgt6bKdLqrAFQjB2JgMUEznx0+OT16fLL/4Oii"
        "vxw2lUcWaCN5vV6vVuvqEgkCRQzUHc0eY4iIywBnpZC0SmZ0NAikOkooPq3aO8WKk1x39tqt30J9"
        "inU3q767ATtID65ROh82PhQY0h4Onhyk3L5/fXH19srJ5AA8i4LuOwvo44/m7gKjD8qisn/vaHlv"
        "rz2ZY6Fr70wYBUFuwXyJF/MSxE5kcrcIC15rEGSnZEREokbFbXJ8HjIKncnjHtpCnSkgup1Q314c"
        "ZOyU4CPpxa4uzzc35xjWkDVsgzL4prdN8YH79/Y++fUT+1xe/fD25b++unx9XVY9CMKTaqrwOSis"
        "ancMYu6m1L328N7Bg88f7N0/wEx1ry0+AIHOEDSeIllv/aabwEQglV1fAxWITAs6oUQRhiWZ5EVx"
        "wLOqUgt23OQoAE5k/S31uCMkFYFab+9fnt28vcCmh63MO3ErXWcdRdLTr56ePnwAz29evP/+n5//"
        "l//zv75/9s6KN1QhocE16KQsxawIDV4SHjw9+Zv/9LvDp0fzw0URDiiDF6n5a8YSJWh3vVlfrqRU"
        "wjiYkLC4Uzp02kRVNLL9vEYMoSqqKjrtI9xKnst2t41D/U7QGPZHBUbvyttnr3785se3f3ixPE15"
        "BsCHzvreVOjqmFPc9x/Nn/Dxb9ZfP188f/bN82KEe4aMuUqQNLoFETFPn/zq00e//nT/0yPdy0Nj"
        "FJTBHIRX9jNLHjb2/vLdxZuL9dUKHuU4404fLekIDDCySMDt3PHuCKeY406jZhqAqdjG7wTBt7fV"
        "CAEgIjCcv774/vff//7RH598dW//ZKEZSGASl03f96U4XTDDydODX8uvkzTvLs679+thU+BKuErN"
        "rhq9CPOymd/f++yvv3zwyyf5aFZ8KGWYQmQhrDfvTE035+uz52/PfzrfXK2aCB2BiunEJ3WYtsId"
        "rbk9IhaBqlb8oqpQcQhZposCG46hGuHkFEABEfJI0LTO5Om7f35+/ubiwWf37z093b+3+PI/fH76"
        "6MiSRRhVirsT1Nlp+/n/8Gm7N/un/+sfXn37kvTMJMHVUUzhSe59/vgX//Hro09P0142FiqiejHw"
        "qLpcvz5//d2r/rq/eXt18ep8uNmoVRWfmNDRtQl3cKNIsPeiu5La2hdu/ZFCsbvxgqMbbVgV3Jip"
        "+BA7aiU8tL/sX968ub7YXJzdPPji9PHTJ3afnZXwEcUjXjNmnd2bP06PL95dUOTNt6/LYDVWFGDe"
        "PP3iydP/8Pm9Lx5hKZboY9AWC0BSkW1VLl9fXL+8XJ1fd9fr5KpAkjH1f1uvP6obu+Jwd5VbH2Zg"
        "i+sAKNVRy0xctsmYO6b3jnQSWEGl4fLsEsrZftuth6HnIMW23xQKihkS5ifzL/72K+R0fn5ezgfb"
        "DCR0lhf39r783df3vnyQD5veB3OvZa5RsOawobRp5gP6m831+VV/tU6uItCoIK5Zop35y+1fOYZ6"
        "0MobOMWJFHJINQ7IokUqX+vutyKlO0Nll3APcU1TlppvzqCvLjfPv/3x2V9+ag9ms5MWTeSMIixn"
        "5LnpzMft418+bZD/9Pd/evndCwo++9WnX/7NL44/P5U97aynbAmNqPaCQS1dnp2/ffHm7Mcz3wyZ"
        "SVVUVTyCUWKEy9NwELXoGSLCmnwMQ2PcClKjoqnil7EceoebQOV7dqW+fUysHx01MZ7GYMQBBWGd"
        "X79df/+HF1T59DefzI9aXTTuJbgy9yhmY27T8mSRv/7kqr/hQkXk4a+e3v/FI9lTV/poIJ2kwR0w"
        "9976d6s337188+z15mLduCbRlFKke2NuQPB4Ad4wgmD3CXOpEmDUzxIyFtFMUXWNAwyukEnZQrrY"
        "2Sw+1gMHjyljtiA+2zX4FUpRMJQ//9NfLq4umra9/8X9PU29G1RS0okAG6yg1eXp4qu/+eXTLz8j"
        "2R4sdC8NLHSqjhUL7u6AIVH7q/X5i7Nv/u6PqzfXyUWRUrzPB++8o9Qy7Z3pw5HQ8G3cnBTKEbRO"
        "8fRuNnQUuwchJZhYqKBLR7JGp2rS6aK6AqAg+cCb1zf/7T//4y+uv/zk15+1x7M008EdIEg3kOJu"
        "XRmw1NlsQQHFB5ZYhlrSIs5iMLDH5nL1/JvnL//4bDjvUpEsKcm0ZXSsLLLbk9jRc7kdDe/YzKlw"
        "uVYGqmbRqbh/xMvjRXddktQIdWKSPzqmCB7um8vNar1u562k/OSXnzRHog292hp1uDuMrilpU0ug"
        "3CyCxpoKMfNC79i9X717dvb6zz+ePX+di2QkhSRAIX57RX9uSM1/3houKlV8UzytW/tSK2vHzRRE"
        "XJV1xC3cCeqwxXjEqMHjCsQ3syoMcGHPF//y4uZqnVN7+vnp4mTZo4hs76Apu3spg0/E2rSj3WnM"
        "rt3FzdkPb7/5r3/o369ykQZZKyb3SSi7q6W8M/14V8FoENIOx0YJ+3BLuFmmBLjAgrwPmvpnPP+k"
        "RFMsJWMOdDfUjqcmiEBsg+vXV9/83Tef3Hzy5FefpINGGoHaaOMU0GrmGTkZcXfSYLD10N0Mz795"
        "8eYvP/XvV+g9M8UaKvGzwPWD4SPXDSDoKd1xWtXo1I4cr3h3MpljLL2dcIDuWwUTo+cfRRCpqUgq"
        "jh6PCB4boFLMfX3VPfvTM3fPuT3+9KQ5XqAhJYlAxEREkCL8IOluZgYDB+/eb969eP/qTy/ePXud"
        "TTNS1X3wZzbyDiKPuPH24t6BNjXPFK5DiZES2sple6/bzwmhVBO7I7I7igdWSMwdQQsgigYJ9NL7"
        "62dvrjarr/Gb0/RgebL0HY5+usTdoxELzpuL67Nnr//09/9i5726KpKI5JS5zd7+ewc1WmBufxhO"
        "Re5Oh/T8sw+gut4qPiIgYzUKRk5wcuS7d9kSH9OmI8TZbwa7vBluCgangTCKiKQpw1qTFeJ0gISh"
        "rIf1+U3qNdUMitzhQ+6MXe3QnVB3tDi19rNC3qkgYXeMIflHxocPjqQeoLtp2dEAbQuZA7tMdWcc"
        "p+qgJ6ZG58uFtNmhbnAb/xo7x8YyCY9KNEI1Nc1sfylZqOKILJruPPrW+LlQCJOV+PmZTu1B8bUc"
        "k5adjUeS+EDn4k81Lt0GlrUxBQSi66MiyCiUYc37sIh54qO/evzZb784+uQ4z3NfBqSoVQymtmZ7"
        "UCGTGnxxsHj41ZPZbPbDP3339tlrmtBNtbqPXTwZzklEduO4O3hCx+AzYubKy0xZPZWcwzsnF83/"
        "hoz/neMONTOtQCRyHDRBWjT3nt579NXTe5/d40xN6WSiABirtm338upEM9rD2cPZk37dueD8+Vsf"
        "YCQEIiq8a2X+jS3GMUPw4Zhoq+odVQSSq+ZvI6CodDCo4C4IGp8hW1kIHYgch7LmmBVRX0sWiMOR"
        "ZXFv/5e/+/XB42NdNhvr6TWZN7kC2XbOopJuimEwVcz3209++1ft3uL3l1fd+XoopEtWhWjEaDLC"
        "Mo+KhXH4tu+ydjntcHmj1QN2scW0zPpBtct0V4r//1ElCpws7kanuGU++sUnv/jbr9uTRZ99NXQ2"
        "mthSfBhsGMyHQiPNfSjDMNjYZ6cKqmys5wxHT45/+z/99YPPH3mGKSy6/Grf6Y6K/ZtGZBr6sd84"
        "ptlEJHMawZYTwsiUC4JilKmXa/dGO4zp7QdE9EuSyrRsDx8c3vviwfFnDzhPBSbOJIkOj2LCaEkz"
        "DwZVcpIU0W0aCVa6IGWdHc4e/PJJV/pSyvWby7IpmSEGkR1TWHfEzy+b78wkvPTulyMEF0imS3UK"
        "U/HLbsHHZMn/fXDBKz1ME1ryw9O9r3/369n9/dKgeA+VNqVpIRykIbl2152vBwDtwaI9mLN4iCZn"
        "JakKG5zCZpmefv3Z4d7BP/4//3AzXPngDTWyrtPbfdS+TPE0t/nAOlT0Y3PzTBJMk/btMuaBZUcG"
        "M1L/P8tbhZUIxXOlJzz66rN7XzxIx/M+ubtJUoXYxFhAvDh7Lzfd2+9/unp9SfL08wcPP3/c7DcI"
        "vhcuKXq8lO6Dm8xl8fjgq//xV6///NOb734yi4qmajOn+ddXCkndfs8p+hrXvnreEE8amfw8dqh8"
        "3MTGSGMZ278xAsM7WABJmvf04acPjz9/PGQrQtIThaR7mAATgr0Pl+urny7efvfm/OU7wOE+y83h"
        "k+N8OBe6QZUmKcqjpdBy1vZw9umvPmVn716f8cbc3IPfqKzQVg6THtUUOH03F7irWBQEMagqVEmR"
        "PxrnpWPJyGQ1amYx9pFsLbaOGhW9ZBj3hRhB8TyfHTw8ao7maKSzAhFJUSMlbvRiAGaS+sv1xY9n"
        "L37/fbnqm0EIXD5/32+Gv8KXR3IyO1wMZtEUAZiqppTMnbCDg72jB8cPnz44e37WX29AV5MkkjRN"
        "MX19f44JpK3IBKCqYixMr5ZWJCVVVReIMMeRDR9VgenzCRpVuYiBW4KPpJFGL6AnaZZte7yQZVMU"
        "nZVilCSJQkopg4h4sWTSd8O7H96eP3+9eb9KFr0QiZ1t3l6//MuLUoZ7nz/URWaLomOCPYoLBCaG"
        "GXQ/LU/2IN5db4QIjUxSeaKtRng9O+HO7KZPotMM0JF7chXmCsNBpYlWoDvWGI1CCeBISlTETjBI"
        "SYGVYqIDHTPNi2Z573B2tMx7uYdzKIVMgIoYaU64q7Nc9cP56t23Ly9fv0smmZqEAMxRNv3Zdy9p"
        "Pmtmy0dHgoQsSCIAa5U0By9sZX66zG2TF+ni9YWtutIbXVWjasZkLPnFz1hiohYTR9vCtEdqPG2I"
        "cuCdRvrb4c9Y019Fu711cOQCqhR3Uz9+eO/Jl5/tPzzUedtLMUExh6LGx4CKJBe76a9+fPfqz8/t"
        "cpOKtNKoeNZMMpHCbH25evn+L1332W+/PHp6Lx+2hBUySwqVcfLwwdHp6bGabC43lz++++Yf/uXd"
        "8zOtHvWW97kti7sOa4qjQyVU1SVq+n8moALgohj5txGWBvUf2V+NKiOniEpetvN7h8unx5w1XaYz"
        "mZm5KZQKgSXJGKys7erF2cXzt927ay1oJStcMdVhIAnJVFbDqly+//YVyXt6X5dNmk8V84Rq0zQp"
        "ZQX25nm2N//p9aub82u76vlh2g+1HDYEClIUu251V1JSYeIOrsPtr34o7B1kOQouOrQEknRxdDA/"
        "Wuq8fbe+NhZtcs5ZoWamjqS5VSlrX725fPWvL/qzEEpK9UlM02kXQXs5bFNefvfjuu+W88Xho+NZ"
        "m714oUMB1cGHwQcfyqyZH98/OH50cv3y6urmjP7xjRPwP6IEukNlqsgnCVCTiGjU8rp+EDdSICqI"
        "+vadeDSQC2uSYUoYVSF5EmlyAVdDR9IomQqDqbWahsv1u/MzMfTnq+7s0i822TWLNNHadJvrEKDR"
        "6H3PyTic3Xz/938+eHg4P9lLy+b40fHe/SObOOqcRGRwa2Z5vpxdiOttvLIbJYS+ARCMxXOARjdg"
        "kkIPixuadWsfTWZl/GQbd3y4AltRAqqaGqVg0/dGQLQ44KXNOae0utrcvL4sq264WNt1l4wKSSp3"
        "o4iJGQj1ibbs1XCxedevNvPz5exksb+/nx9oYXFnSikojuKWZ+1sMYfK7ZM0RumEXaldWzUOmmyQ"
        "jDVSiNqXRBfNbnSrZOlupCFSK7RHeZtIggpdcCtHE0jXc85QLc7eCaWDwTst541vynC56t5do3N1"
        "Jk1JmG4TodG74zt4WlUjh5SM6/P1MAxIKj2TZA4d03gYC93gKefUJkmK8hHBUGrbQkgzLE6sgapW"
        "QgmAiGp4qVoHXtN6uM1OTRjad/fah+kaFVFtZq3mhuYZqkwKpJQT0b+/WZ9dbs5vtGemiGoS0VGx"
        "t3f9EF/ARZkD1zm44fWb8/PX7/fu77eHbU6ZGEuJzJpZO18uqNEzojK2n97pS9DbR2xIPSNAdvmX"
        "wHlbu+sfVcEKWwRRy1ed0ejaIqki1KzaNiJSupKiCh1QqHfD+t1V//6G66KUJJqj5fwjoVr1fbc+"
        "iZSXChyleH81XLx4N5vPj54ct8uWeSToVHLOzXwGFahENZXWQG9rBKICPp6iMl5KkK6RaVSVpBAX"
        "0Rxob7IoP1dMpKpG59gwXiVFjyIJJRZNWwZ263Xf9TRXomy64abbXFynng0liaY4JmzEWv9dy1VV"
        "PZAFmE3fvXhzcXFx/Oh4driYL+epafJi1s6bk/3jZbPImshCUlMCa3/u9hEkySy3THO1OqopJapG"
        "fRSQtv5oNEl34ZDWyjeTaODc8n7jrano/d33rz1rP2xYAHcFyzCwd+1MCRUdVVoFEKHsdHz+d4co"
        "1QmR0pfh0q/tfHN2c9M2UNWcUqNn86XddNK7VLfDepKZbguFEkS0FngBrLWsjH4lj8IqVVCgKtt8"
        "PlVsJ+K89Vo7WaFJ/KOrFiG5sfOf3nrVTAUgdAESpIGISJybVq8i9AMm8Od0Jz5XRqhLlWSDdRer"
        "boLg4+EFilRLGKcMvE9bfuQxf4agmaSfVKBagvf2EadP5wV+CPMqsTg2qSHWPI4hkDhrAJEfBTSF"
        "+QLyWGYjBGn1wBypOYOx5q2mGbWm0HGrOkuiWyuyrgIgpewVfAugHudwQZUqdBVJYI5wGQBVq3t2"
        "GZuvXLa2JkpBh2iN2RnZHTUrLGPx7444dhHNR0PSqN0iJSodpma2mkLGSP2NYS52PN3uAqjEMUv+"
        "4XMiAnQwTSl6TO9JQH1UW0icqqZS65qREPj5VtJHGaY31kxFkVLKOSMlVaW4iOR6AJnAJYrk4CNf"
        "p3SSESVJXeb4OYhgFYZGxEi7Sy1h83dM3I6vEeHIjFT9idMrIrU+cSdb6ddgbLxDUEjj3z2QeJAE"
        "qklYrYY4A51orEQc0KhKWpxKEyUdSAk5s83MKdyLENmHIpIkKVIe2DV1YbfGuJqxu56/NsgIEW3K"
        "InFk2vYLkwG68+HOamN3fnfGtKNITrEfgj0THbujx2UY7VdUJUW5XWiqciepGH1tEQ9DBBQVikBF"
        "m5zatkkCUyMygwbMybIWRaMV50z94wCmNyAtiwJR0z/m+mIxxjTFhKlEJHG6iQsVpAqx7SQbbeFY"
        "MjFRXTFZYCtAjr3HmBr0RqHsnq8TZYri0duUGB0AxHg0HNPUiBUeOidPWpI083k7a1JKg5m7Z0QN"
        "UU5skjVKI8yipRUjfzO17+bpjFdnfYURRE42SEe3pQTjtM4oQZOqw1PBfkxad+q7KtUmY5i001p/"
        "C4nsDLm1WwlwR0E8CqrGLBNTmB4A4ilsXlI0CW1u9ufNsk1JHCylZOkLk2qTrWk651ykSaoOsE4m"
        "jaBm57VcBDtRWI2tI/yauNVwQ5gCM3ptLgxkMWWLb6VwiCn6UMTJHKMPq4+6AxeACZKA3EY9CItG"
        "S2OdmIBJap81IDmpZkESa4RzaQ4Xi4MFEsy46XpFXwSQnNgkz7koXGUsCbm1LB867+2KffCuGJVC"
        "P/z+aP9054JoX921BfGDbuH1rftMxkt3XjVASlySAiKrJqkp2wxRooE2ohloVHJWaVUXudmfzw4W"
        "zbzRnPph2Gz6jLXJISSpNFmWM3MUG5okQgprvRSAXUn57gl1SIzTIEfNGmcwfhlVZar6VDmOPmK7"
        "5p6lpjpH7aiXxqmQMmlM+Jq6C7ml/sNiRKJs5LqTqtDB2qWspKooRHPKWb3RMk/N4SLfP5rtz5tZ"
        "a6Lrrry/uMo6mA/FKZI0LWb9poiWnBQOhbvt0HO7a3tnTxFTtdvE7O36o8mmxMYJDD5JCuJKsdDz"
        "STFFfCzLIBFgzOtBd+Ntb+1ZgXqCSHXjnEC2Bg6mJ1EFU0LOWRqxJnHRpqO95YPj2XIGla731aa7"
        "ut5kH3puTBeNa9a59LOeQ5mJCJFMFEYiuMoqB919oR3tHtOZNdbG1peoCjy8YVw7uoM4UmFcewn9"
        "xHjqAOOurDwjIc403rtyQ/FvFcR0nu9uxOgpbk4PaJsS2gxt4E3mssHRfnvv6PD0mIu0KXaz3qzX"
        "Xdf1uawHv15J3tPZjI1gOXO366v1XpZ5xaqmRbfGZayBHUvqSVLr1q4uabfYQgg4py730QQw9E4w"
        "4k6wpl3ikNkwNNMBQbvWbToIZzRtohQf605GV1/37QQFVQHPKTeN5lY5yz5v8vH+4pP7+0/vH5we"
        "9vCr9xdvXp+tVxuSuRsKrzaz+ZzqbJLOW3cfiq27AtiMolTJThsLRsYnh2vVmomMurvaeDDVZGJ0"
        "vRht6hSnSHgokTgNsjY511ZmQkAHJ6Z61xjVTVyBbJTLEIhzld3C+rgCCt3p/pVGc5uR2ySzXJZN"
        "fnDYPD49+PLR7P5B0+Zu091cdy9fn626gYLsnUF6rjqmpKqpybKYFfMOayFF2ALqIuLqiGMxp+al"
        "CdHtaMctAmc3fv2oUJJEBOxxcA44xlcSyBJOjHXHU7YzvPdutBUxVA3KSGqKCJcS3LNKEqSs2gpn"
        "uSxbP5rPHp8ef/H43uePZN6su2H9/vLicvX+4nrwRG9yQ+Hg5eImJU2zbAByag/3imonK9v0S8rc"
        "JSVF8ejvCeJuFE5g8FFdI/tbiXckhGXZLpqyHv00SSTRsyZPWkkIEvXoKAkDFBvXq5wBZzShx0Yb"
        "jwXcDg1GQmU6bz1nbRK1EbaNLRo7Wc4/uX/0xeN7f/VocbhHkaHn82c/PXvxqtSTP1NOonC3rvj1"
        "Gm2jiwZZkVUWrZMdKFLcvDVm0WRS43dAplNAopK8wtQQ2kQgpNE5u0hW+mRZFBCYEilpkmoXSHEn"
        "IkVqXsMLxnmcsLBNNZGgY2XzKHSIcIQQDklSj4gSMkvJKq1ikdPpfvv4ZP/zR3sPj9uDZW7b9+8u"
        "vv3X5z+9eHt+fumMhjTkMOMw4qYvvGzuH3HZDoI0a1W1B2+kW6+7hciCaBKzQ+AaEUdxRBzthFSB"
        "yVglXiFQ7B1A3OKMc1GKS/AlWVSlCMY8gKgJI2yXOMPEManj6ARZUZU4RlQl415TFZKpSZoSckIC"
        "chqSWgufJxwuDh4fHX527/SzB8v9BV2M6ceXZ//l//5v5xfXvQO5jWfknHPQsSgs66GcX4st8v68"
        "KFwk7S2QG86arutLP6SBDTxBEpmhTdYseYdQdyAOdWEaGzFUET3NKaWsUBXCsjZN0ialrNKk0XUI"
        "FMnog7G4xWGy8V+DhFYI6hH38b9AbOsFw2hT4gjXwEYWQLhVz8pZnh0tl/cO5qdHew8Ol6d7RX09"
        "lLIqz//wr9/88dsXP7zStsWs4ZjbzlmbWlIacHPdM3KAbWIWSUnmUrKURkrJ6FyLJ7NEz44MaSq/"
        "HwqdAjMEzI+AW1WTiAhTSk3KEAeaJk62Vs1Jm7zNgivhkqywuJoljmmQaBKPAtyxUH43CuFYN1fT"
        "YHE0B5oksyzzNu+1+XRvdrS/d3K4OJilWd70w/urzeXF+i9/efH9dy/fn18dHh9pO5uMVC6zMTc8"
        "pip674e1i861aQc6VKTV1C7ERQp8KDb01pe+DDAXEreKiWvXutJckMYCVFHARNPY+ATRIagQqm6p"
        "vK2Lod5OU6kT9Xxn1e35FoCqpKRjHFYJ1lkzz21qlvPZ/mJ5eLA8WaZ5budNbhpX3XS26voffnj9"
        "7Pmry6vh4rozySYZY3s7gPzlf/q6loCPcVABB3hvZWW27ofBfDDviyMhaUKCzJKXQbi806If9ZvR"
        "oxKHASTRMb52kaQatT2Y/n+FyExIZTx3pXOn2F2hTCMmmEiyqW0qjiEbf0XWrFnbWc5tauZzmSVJ"
        "GMys8Ors5up6c3m1Or9cXVwPXWd5vjh58rhtWybtPIrPPd//xafbFwGm8MTom2LXN+ur1fr6ZjUM"
        "1g2WIGZ0L0Az1iD6+IbRseEx6+j9EI3Z7r50ZGl0KoFS1axT7+luvqH67NgZul3LbQSfVIORjQ9T"
        "Smm0xKoRSquLrM2l0NxLX95fXL2/uLm4vOoGdkMBJbXzWZNdUMxYLASR39+s4xDmehbEzpJF2nq+"
        "XLTzWbfp+77vBvZ9Hw2t9QCwqTOskpNxUggE4ym7GMkP2f7goLul1FDUIcUJnzJ2E3enlZNAuLba"
        "ICicOJ+xqVBiJUSQPE7ohVhhlOD2ZVh3fbda32y69VUX/6dIiXNAJBMoTuuLiEQFYyxz/n//6U9j"
        "71t90vZn9dq1PA4yhV8gAIeDox+RKJ3aMv1T8DLqSBB6qmpWK7p5ewCABdMeEo8oMs50cmLk238m"
        "Zezjf0sBuERHisCM5m4c2SjkSOL79irW+Qpns+b4+DCMQ/7Hf/72w2f8zAhzN/lEfPRfODGdm/nx"
        "dqHdmuvt+NnU2vb+U+3vx8ckF0DdvbhZcTMW7v4PJPWeuyPSWyenBwfHR4lK8P8DElLUA5OIS54A"
        "AAAASUVORK5CYII="
    ),
    "tpl-home-tasks.png": (
        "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"
        "u3VIAAAAAElFTkSuQmCC"
    ),
    "tpl-istalam-txt.png": (
        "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"
        "QmCC"
    ),
    "tpl-lamp.png": (
        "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"
    ),
    "tpl-popup-x.png": (
        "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"
        "AElFTkSuQmCC"
    ),
    "tpl-tab-checkin-txt.png": (
        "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"
    ),
    "tpl-tab-daily.png": (
        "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"
        "wkBrXQkbY2NjALCx9qI+1lhYPNEYm7jx9rvdbldEdBA0GuPVsLK3s727tz0zO1uvjy2dODM9s3Dh"
        "0tU4jgl1WK1NTk6urz3b2lznJNJk7TOUiCikF6tPv/nms/HJqenZhbMXryycPBN129aAmFRQrdbH"
        "xsaI6H/4H/+nbmcfERWgCgMiCsKqfdtut7e3N8fHJ89fuDK/sBR123FsmDkIgkqlMlarP/zu/vKj"
        "h8CxUlbfrwSIlLIqf2EWBKUIQbmoRX33CotVwvrY+I1b712++tbk9KwKNCem02212+1ut510oziJ"
        "7H12Uae9sf782crDdmtXKwRQiCiMgmBM/PzZkzPnr7713ocXrtzodttRFIFhFQb12sT07Fygw/d/"
        "8XEUdYio0RgHIhPHH/3qt2+98z7HkY29rZQaH5sem5gMKlVA0mH1xMmzU9OzF6/ebLebzKB0ODs7"
        "D6SqtfF33v/VuQtXjYmVCsIwrNfrO1vr9+583tzfzmyyAEDA4YQTQwJKKYXS11/uyFPXm5NvPDj5"
        "OiIwW7bR7mG5lCG9jRYUIGvCMFRBSEqJERZmRNYKVYBaYxCQDkAZq1x7c+iRD6/W8sISo1565P7a"
        "39nutNvbm2tbmy9Wnj6cnJipNeqa1Iu11ebuTidOKpXg4uVrU9OzYRiS9Ts1IJzEJul220lktjfX"
        "19afP3743dzC4tzC4szs/NT0bLVaB6Io7rT39x59d2/1+dP19fWFhYW5hcXxyalarVGvjYWToQpC"
        "Ioq7nfUXzx7ev9va38/doQAEYGdr/e7XX9Sq9TPnr0zPLoSV2uTUjNaaSCulgAJABOALl664zYo5"
        "SZIkiTpxFLU7z1aWnz19vL29eeLEqZm5+cmpmenpaR1UgLQkSdRpd1q7T5cfPvzuXhJ3FbqqBUgh"
        "MScmjtrNfeHEaqxkoDOtw2q13pidXZxdOBGzefjt3b393db+XrO11+12u922iZPExJIYERNFUXN/"
        "e2drnTkhcnakqECA2s39219+TqQvXb01PTMThlUiAtKWTNvapsNKKg9GkySJ0ksnzxCRUkRoCTpw"
        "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"
    ),
    "tpl-tab-tarqia-txt.png": (
        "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"
    ),
    "tpl-tab-tarqia.png": (
        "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"
        "SUVORK5CYII="
    ),
}
def _bootstrap_templates():
    """يفكّ صور القوالب المضمّنة جوه السكربت نفسه عند أول تشغيل -
    السكربت ملف واحد شامل، مش محتاج أي ملفات جنبه"""
    import base64
    written = []
    for name, b64 in _EMBEDDED_TEMPLATES.items():
        if not os.path.exists(name):
            with open(name, "wb") as f:
                f.write(base64.b64decode(b64))
            written.append(name)
    return written


def export_debug():
    """ينسخ لقطات التشخيص في التنزيلات عشان توصلنا بسهولة من واتساب"""
    dst = "/sdcard/Download/fatihoun-debug"
    try:
        os.makedirs(dst, exist_ok=True)
        n = 0
        for name in sorted(os.listdir(DEBUG_DIR)):
            src = os.path.join(DEBUG_DIR, name)
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(dst, name))
                n += 1
        print("نقلت " + str(n) + " ملف تشخيص في: التنزيلات/fatihoun-debug")
        print("ابعتها من واتساب: إرفاق > مستند > Download > fatihoun-debug")
    except Exception as e:
        dbg("debug export: مقدرتش أنسخ للتنزيلات: " + str(e))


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
    finally:
        flush_debug()
        export_debug()
    print("ملفات التشخيص في مجلد debug - ابعت debug/log.txt والصور لو حاجة مشتغلتش")


if __name__ == "__main__":
    main()




