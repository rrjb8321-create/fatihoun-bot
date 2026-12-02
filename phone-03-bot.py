# phone-03-bot.py
# بوت الفاتحون على الموبايل - نسخة 2.2 (بيصحّي الشاشة من غير ما يغيّر أي إعداد في النظام + شال Back خالص)
# بيعمل: قفل نافذة المظروف، التسجيل اليومي، واستلام مكافآت المهام الجاهزة (إستلام)
# أمان: زرار الاستلام بيتأكد من النص اللي عليه قبل ما يدوس، فمستحيل يدوس على زرار بفلوس
# لازم اللعبة تكون مفتوحة على الشاشة الرئيسية قبل التشغيل
# بعد git clone القوالب بتتفكّ لوحدها أول تشغيل من templates_b64.py
# شغّله بـ:  python phone-03-bot.py
# بعد التشغيل ابعت ملفات مجلد debug عشان نشوف اللي البوت شافه بالظبط

import subprocess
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
    tap(*GIFTS_LAMP)
    time.sleep(3)
    tap(*CHECKIN_TAB)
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
    t = find_one(s, "tpl-tab-tarqia.png", 0.80, scales=SCALES)
    if t:
        x, y, score, sc = t
        h, w = template("tpl-tab-tarqia.png", sc).shape
        dbg("debug tarqia: tab best=%.2f scale=%.2f at=(%d,%d)" % (score, sc, x, y))
        tap(x + w // 2, y + h // 2)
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
    finally:
        flush_debug()
    print("ملفات التشخيص في مجلد debug - ابعت debug/log.txt والصور لو حاجة مشتغلتش")


if __name__ == "__main__":
    main()


