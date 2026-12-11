"""channel2 procedural sound effects (numpy/scipy). Every sound is synthesised, so there are no licensing questions.
Usage: build a Bus, call bus.add(t, sound, gain_db, pan), then bus.render().
Sounds return mono float arrays at SR, peak-normalised to 1.0 (gain is applied when placed)."""
import math
import numpy as np
import scipy.signal as ss

SR = 44100
_rng = np.random.default_rng(11)


def seed(s):
    global _rng
    _rng = np.random.default_rng(s)


def N(d): return max(int(round(d * SR)), 1)
def T(d): return np.arange(N(d)) / SR
def noise(d): return _rng.standard_normal(N(d))


def pink(d):
    n = N(d); X = np.fft.rfft(_rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1 / SR); f[0] = f[1]
    y = np.fft.irfft(X / np.sqrt(f), n); return y / (np.std(y) + 1e-12)


def _sos(kind, f, order=2):
    return ss.butter(order, f, btype=kind, fs=SR, output="sos")
def bp(x, lo, hi, order=2): return ss.sosfilt(_sos("band", [lo, min(hi, SR / 2 - 100)], order), x)
def lp(x, f, order=2): return ss.sosfilt(_sos("low", f, order), x)
def hp(x, f, order=2): return ss.sosfilt(_sos("high", f, order), x)


def sumx(*parts):
    """sum (gain, signal) pairs of different lengths"""
    n = max(len(x) for _, x in parts); y = np.zeros(n)
    for g, x in parts: y[:len(x)] += g * x
    return y


def peak(x, p=1.0):
    m = np.max(np.abs(x)) if len(x) else 0
    return x * (p / m) if m > 0 else x


def fade(x, a=0.002, r=0.01):
    x = x.copy(); na, nr = min(N(a), len(x)), min(N(r), len(x))
    if na > 1: x[:na] *= np.linspace(0, 1, na)
    if nr > 1: x[-nr:] *= np.linspace(1, 0, nr)
    return x


def bump(u, p=0.55, k=1.0):
    """0..1..0 envelope over u in [0,1] with the peak at p"""
    u = np.clip(u, 0, 1); w = np.where(u < p, 0.5 * u / p, 0.5 + 0.5 * (u - p) / (1 - p))
    return np.sin(np.pi * w) ** (2 * k)


def resonate(x, freqs, qs, gains=None):
    y = np.zeros_like(x)
    for i, (f, q) in enumerate(zip(freqs, qs)):
        if f >= SR / 2 - 200: continue
        b, a = ss.iirpeak(f, q, fs=SR); y += ss.lfilter(b, a, x) * (gains[i] if gains else 1.0)
    return y


def shaped_noise(d, fc_fn, bw_oct, amp_fn, src=None, nper=1024):
    """noise through a moving band-pass (log-gaussian, bw in octaves) with an amplitude curve; fc_fn/amp_fn take time in s"""
    pad = 0.05; x = src if src is not None else noise(d + pad)
    hop = nper // 4
    f, tt, Z = ss.stft(x, SR, nperseg=nper, noverlap=nper - hop)
    fc = np.maximum(np.asarray(fc_fn(tt), float), 30.0)
    lf = np.log2(np.maximum(f, 20.0))[:, None]; lc = np.log2(fc)[None, :]
    bw = np.asarray(bw_oct(tt) if callable(bw_oct) else bw_oct, float)
    W = np.exp(-0.5 * ((lf - lc) / (bw / 2.355)) ** 2)
    Z = Z * W * np.asarray(amp_fn(tt), float)[None, :]
    _, y = ss.istft(Z, SR, nperseg=nper, noverlap=nper - hop)
    return y[:N(d)]


# ------------------------------------------------------------------------------------------- air / motion
def whoosh(d=0.5, f_peak=1400, p=0.55, bw=1.3, low=0.35, body=0.3, k=1.0):
    """a pass-by swoosh: band of noise rising to f_peak at the loudest point then falling; body = low rumble layer"""
    fc = lambda t: f_peak * (low + (1 - low) * bump(t / d, p, 0.7))
    amp = lambda t: bump(t / d, p, k)
    y = shaped_noise(d, fc, bw, amp)
    if body > 0:
        b = lp(noise(d), 260) * bump(T(d) / d, p, k); y = peak(y) + body * peak(b)
    return peak(fade(y, 0.005, 0.03))


def spin_whoosh(angle, rate, t0, t1, ref_w=14.0, f_lo=220, f_per_w=85.0, blades=2):
    """whooshes driven by a rotation curve (radians sampled at `rate`): one swish each time the staff turns side-on.
    Loudness and pitch follow the angular speed."""
    i0, i1 = int(t0 * rate), int(t1 * rate); a = np.asarray(angle[i0:i1 + 2], float)
    w = np.abs(np.gradient(a) * rate)
    d = (i1 - i0) / rate; tt = np.arange(len(a)) / rate
    wf = lambda t: np.interp(t, tt, w)
    af = lambda t: np.interp(t, tt, a)
    def amp(t):
        g = np.clip(wf(t) / ref_w, 0, 1.5) ** 0.9
        blade = 0.3 + 0.7 * np.abs(np.sin(af(t) * blades / 2)) ** 4
        return g * blade
    y = shaped_noise(d, lambda t: f_lo + f_per_w * wf(t), 1.2, amp)
    b = lp(noise(d), 300) * np.interp(T(d), tt, np.clip(w / ref_w, 0, 1.5)); y = peak(y) + 0.25 * peak(b)
    return peak(fade(y, 0.01, 0.05))


def ambience(d, level=1.0):
    """waterfall roar: pink noise, mostly mids, slow surges; returns stereo (n,2)"""
    out = []
    for c in range(2):
        x = pink(d); x = bp(x, 140, 6500, 2)
        mod = 1 + 0.12 * np.sin(2 * np.pi * 0.11 * T(d) + c) + 0.08 * np.sin(2 * np.pi * 0.37 * T(d) + 2 * c)
        hiss = hp(noise(d), 2500) * 0.25
        out.append((x + hiss) * mod)
    y = np.stack(out, 1); return y / np.max(np.abs(y)) * level


# ------------------------------------------------------------------------------------------- impacts
BAR = [1.0, 2.756, 5.404, 8.933, 13.34]          # free-free bar modes (iron rod)
def modal(d, f0, ratios=BAR, decays=(0.9, 0.55, 0.32, 0.18, 0.1), amps=(1.0, 0.6, 0.42, 0.25, 0.15), detune=0.0018,
          click=0.5, click_band=(2500, 9000), click_tau=0.003):
    t = T(d); y = np.zeros_like(t)
    for r, dc, a in zip(ratios, decays, amps):
        f = f0 * r
        if f > SR / 2 - 500: continue
        for dt in (-detune, detune):
            y += 0.5 * a * np.sin(2 * np.pi * f * (1 + dt) * t + _rng.uniform(0, 6.28)) * np.exp(-t / dc)
    if click > 0: y = peak(y) + click * peak(bp(noise(d), *click_band) * np.exp(-t / click_tau))
    return peak(fade(y, 0.0008, 0.02))


def thud(d=0.35, f1=95, f2=45, tau=0.12, nz=0.5):
    t = T(d); f = f2 + (f1 - f2) * np.exp(-t / 0.05)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / tau)
    y = peak(y) + nz * peak(lp(noise(d), 220) * np.exp(-t / (tau * 0.6)))
    return peak(fade(y, 0.001, 0.03))


def metal_hit(f0=480, d=1.2, bright=1.0, body=0.4):
    """a struck iron rod"""
    y = modal(d, f0, decays=(0.9 * d, 0.5 * d, 0.28 * d, 0.15 * d, 0.08 * d), amps=(1.0, 0.6 * bright, 0.45 * bright, 0.3 * bright, 0.2 * bright))
    if body > 0: y = sumx((1, peak(y)), (body, thud(d, 120, 60, 0.08, 0.6)))
    return peak(y)


def clank_stone(f0=380):
    """iron staff landing on limestone"""
    d = 0.9; t = T(d)
    stone = bp(noise(d), 300, 2600) * np.exp(-t / 0.018)
    y = sumx((0.8, metal_hit(f0, 0.7, 0.8, 0.0)), (0.9, peak(stone)), (0.7, thud(d, 110, 50, 0.07, 0.8)))
    return peak(y)


def crack(f_ring=520):
    """the staff snapping: sharp transient, crackle, low boom, ringing iron, spark sizzle"""
    d = 1.6; t = T(d)
    tr = hp(noise(d), 2500) * np.exp(-t / 0.004)
    imp = np.zeros(N(d)); idx = (_rng.exponential(1 / 260, 60).cumsum() * SR).astype(int); idx = idx[idx < N(0.16)]
    imp[idx] = _rng.uniform(0.3, 1.0, len(idx)) * np.exp(-idx / SR / 0.06)
    crk = bp(imp, 1200, 7500)
    boom = thud(d, 70, 36, 0.28, 0.7)
    ring = modal(d, f_ring, decays=(1.1, 0.6, 0.35, 0.2, 0.12))
    shat = bp(noise(d), 1800, 9000) * np.exp(-t / 0.05)
    y = 1.0 * peak(tr) + 0.6 * peak(crk) + 0.9 * boom + 0.45 * ring + 0.35 * peak(shat)
    return peak(fade(y, 0.0005, 0.05))


def sizzle(d=0.8, rate=90):
    """falling sparks: tiny bright crackles thinning out"""
    imp = np.zeros(N(d)); idx = (_rng.exponential(1 / rate, int(rate * d * 2)).cumsum() * SR).astype(int); idx = idx[idx < N(d)]
    imp[idx] = _rng.uniform(0.2, 1.0, len(idx))
    y = hp(imp, 3500) * np.exp(-T(d) / (d * 0.45)) + 0.15 * hp(noise(d), 5000) * np.exp(-T(d) / (d * 0.3))
    return peak(fade(y, 0.002, 0.05))


def wood_knock(f0=420, d=0.25, body=0.5, click=0.6):
    t = T(d); y = np.zeros_like(t)
    for r, dc, a in ((1.0, 0.07, 1.0), (2.13, 0.045, 0.55), (3.6, 0.03, 0.35), (5.2, 0.02, 0.2)):
        y += a * np.sin(2 * np.pi * f0 * r * t + _rng.uniform(0, 6)) * np.exp(-t / dc)
    y = peak(y) + click * peak(bp(noise(d), 1200, 6000) * np.exp(-t / 0.004))
    if body > 0: y = sumx((1, y), (body, thud(d, 110, 70, 0.05, 0.3)))
    return peak(fade(y, 0.0005, 0.02))


def bonk():
    """comic head bonk: hollow knock + falling 'boing' + a bit of iron ring"""
    d = 0.9; t = T(d)
    f = 520 * np.exp(-t / 0.18) + 260
    boing = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.22) * (1 + 0.25 * np.sin(2 * np.pi * 18 * t))
    y = sumx((0.9, wood_knock(190, d, 0.9, 0.8)), (0.55, peak(boing)), (0.35, metal_hit(640, 0.6, 0.7, 0)))
    return peak(y)


def pop(f1=950, f2=330, d=0.08, click=0.25):
    """cartoon 'bloop' for things appearing"""
    t = T(d); f = f2 + (f1 - f2) * np.exp(-t / (d * 0.3))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (d * 0.4))
    y = peak(y) + click * peak(bp(noise(d), 2000, 8000) * np.exp(-t / 0.002))
    return peak(fade(y, 0.001, 0.01))


def squirt(d=0.16):
    """glue squeeze: wet noise sweeping up with a gurgle"""
    t = T(d)
    am = 0.6 + 0.4 * np.abs(np.sin(2 * np.pi * 34 * t + _rng.uniform(0, 3)))
    y = shaped_noise(d, lambda tt: 650 + 2400 * (tt / d), 0.8, lambda tt: bump(tt / d, 0.35)) * am
    g = np.sin(2 * np.pi * np.cumsum(300 + 500 * t / d + 60 * np.sin(2 * np.pi * 40 * t)) / SR) * bump(t / d, 0.4) * 0.35
    return peak(fade(peak(y) + g, 0.003, 0.02))


def plip(): return pop(1500, 700, 0.045, 0.1)


def rustle(d=0.25, lo=1800, hi=9000, grain=140):
    """rope / fibre rustle"""
    t = T(d); g = np.abs(lp(noise(d), grain)); g /= g.max() + 1e-9
    y = bp(noise(d), lo, hi) * g * bump(t / d, 0.4)
    return peak(fade(y, 0.003, 0.02))


def creak(d=0.3, r0=70, r1=110, f_res=(480, 1150, 2300), q=12):
    """stick-slip creak (rope / wood under strain)"""
    t = T(d); r = r0 + (r1 - r0) * (t / d) + 8 * np.sin(2 * np.pi * 7 * t)
    ph = np.cumsum(r) / SR; imp = np.zeros(N(d)); idx = np.where(np.diff(np.floor(ph)) > 0)[0]
    imp[idx] = _rng.uniform(0.6, 1.0, len(idx))
    y = resonate(imp, f_res, [q] * len(f_res), [1.0, 0.7, 0.4]) * bump(t / d, 0.45, 0.6)
    return peak(fade(y, 0.004, 0.03))


def grind(d=0.6, buzz=95, band=(1500, 6500), whine=3400):
    """metal grinding (file / grinder on iron)"""
    t = T(d); g = np.abs(lp(noise(d), 60)); g = 0.4 + 0.6 * g / (g.max() + 1e-9)
    saw = ss.sawtooth(2 * np.pi * np.cumsum(buzz + 10 * np.sin(2 * np.pi * 5 * t)) / SR)
    y = 0.6 * peak(bp(noise(d), *band)) * g + 0.35 * peak(bp(saw, 200, 3000)) + 0.12 * np.sin(2 * np.pi * np.cumsum(whine + 80 * np.sin(2 * np.pi * 6 * t)) / SR)
    y *= bump(t / d, 0.2, 0.35)
    return peak(fade(y, 0.01, 0.04))


def carve(d=0.7):
    """router / chisel carving into the joint: lower, crunchier"""
    t = T(d); g = np.abs(lp(noise(d), 35)); g = 0.3 + 0.7 * g / (g.max() + 1e-9)
    crunch = np.zeros(N(d)); idx = (_rng.exponential(1 / 70, 200).cumsum() * SR).astype(int); idx = idx[idx < N(d)]
    crunch[idx] = _rng.uniform(0.3, 1.0, len(idx))
    y = 0.6 * peak(bp(noise(d), 500, 3200)) * g + 0.5 * peak(bp(crunch, 700, 5000)) + 0.3 * peak(bp(ss.sawtooth(2 * np.pi * 68 * t), 100, 1500))
    y = lp(y * bump(t / d, 0.15, 0.3), 5200, 4)
    return peak(fade(y, 0.01, 0.04))


def tinkles(d=0.6, n=10, f=(3200, 6500), tau=0.04):
    """small metal flakes / bits pinging"""
    y = np.zeros(N(d))
    for _ in range(n):
        s = modal(0.15, _rng.uniform(*f), ratios=[1, 2.4, 4.1], decays=(tau, tau * 0.6, tau * 0.4), amps=(1, 0.4, 0.2), click=0.2)
        i = int(_rng.uniform(0, d - 0.15) * SR); y[i:i + len(s)] += s * _rng.uniform(0.3, 1.0)
    return peak(y)


def chips(d=0.35, n=8):
    """wood chips flying / landing"""
    y = np.zeros(N(d))
    for _ in range(n):
        s = wood_knock(_rng.uniform(1300, 2800), 0.06, 0.0, 0.5)
        i = int(_rng.uniform(0, d - 0.06) * SR); y[i:i + len(s)] += s * _rng.uniform(0.3, 1.0)
    return peak(y)


def slide(d=0.4, lo=1200, hi=5500):
    """metal sliding on metal"""
    t = T(d); y = shaped_noise(d, lambda tt: lo + (hi - lo) * 0.5 * (1 + np.sin(np.pi * (tt / d - 0.5))), 1.0, lambda tt: bump(tt / d, 0.5, 0.6))
    return peak(fade(y, 0.005, 0.03))


def shing(d=0.3, f=3800):
    """blade swipe ending in a ring"""
    t = T(d)
    sw = shaped_noise(d, lambda tt: 1500 + 3500 * tt / d, 0.7, lambda tt: bump(tt / d, 0.75))
    ring = modal(d, f, ratios=[1, 1.5, 2.2], decays=(0.25, 0.15, 0.1), amps=(1, 0.5, 0.3), click=0.0)
    ring = np.concatenate([np.zeros(N(d * 0.65)), ring])[:N(d)]
    return peak(fade(peak(sw) + 0.5 * ring, 0.003, 0.02))


def bell(f0=1568, d=1.4, amps=(1.0, 0.55, 0.35, 0.22, 0.12)):
    t = T(d); y = np.zeros_like(t)
    for r, dc, a in zip((1.0, 2.0, 2.76, 4.07, 5.4), (0.9, 0.5, 0.35, 0.22, 0.15), amps):
        y += a * np.sin(2 * np.pi * f0 * r * t) * np.exp(-t / (dc * d / 1.4))
    return peak(fade(y, 0.004, 0.05))


def sparkle(d=0.45, base=2093, steps=(0, 2, 4, 7, 9, 12)):
    y = np.zeros(N(d))
    for i, s in enumerate(steps):
        b = bell(base * 2 ** (s / 12), 0.25, (1, 0.3, 0.15, 0.05, 0.02)); j = int(i * 0.045 * SR)
        y[j:j + len(b)] += b[:len(y) - j] * (0.6 + 0.4 * i / len(steps))
    return peak(y)


def ding(f0=1760): return peak(sumx((1, bell(f0, 0.9)), (0.4, sparkle(0.4, f0 * 1.5))))


def lock_click():
    a = wood_knock(900, 0.08, 0.0, 0.9); b = wood_knock(650, 0.12, 0.3, 0.7)
    y = np.zeros(N(0.2)); y[:len(a)] += a; j = N(0.045); y[j:j + len(b)] += b[:len(y) - j]
    return peak(y)


# ------------------------------------------------------------------------------------------- the bus
class Bus:
    def __init__(self, dur):
        self.y = np.zeros((N(dur) + SR, 2))

    def add(self, t, x, gain_db=0.0, pan=0.0):
        if x.ndim == 1:
            a = (pan + 1) * np.pi / 4; x = np.stack([x * math.cos(a), x * math.sin(a)], 1) * math.sqrt(2)
        i = int(round(t * SR)); j = min(i + len(x), len(self.y))
        if i < 0: x = x[-i:]; i = 0
        self.y[i:j] += x[:j - i] * 10 ** (gain_db / 20)

    def render(self, dur): return self.y[:N(dur)]


# ------------------------------------------------------------------------------------------- water, earth, crowd (river episode)
def bubble(f0=500, f1=1100, d=0.06):
    """the 'bloop' of something entering water: a rising resonant chirp"""
    t = T(d); f = f0 + (f1 - f0) * (t / d) ** 0.6
    return peak(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (d * 0.35)) * (1 - np.exp(-t / 0.002)))


def patter(d=0.9, n=18, f=(900, 2600)):
    """droplets falling back onto the water"""
    y = np.zeros(N(d))
    for _ in range(n):
        b = bubble(_rng.uniform(*f), _rng.uniform(*f) * 1.6, _rng.uniform(0.02, 0.045))
        i = int(_rng.uniform(0.05, d - 0.06) ** 0.8 * SR) if d > 0.1 else 0
        i = min(i, len(y) - len(b)); y[i:i + len(b)] += b * _rng.uniform(0.2, 1.0)
    return peak(y)


def splash_water(size=1.0):
    """object hits water: plunk + spray burst + droplets patter; size ~0.5 (pebble) .. 2 (log/raft)"""
    d = 0.6 + 0.8 * size; t = T(d)
    plunk = bubble(260 / size ** 0.4, 900 / size ** 0.3, 0.07 * size ** 0.5)
    spray = bp(noise(d), 500, 7000) * np.exp(-t / (0.08 + 0.12 * size)) * (1 - np.exp(-t / 0.004))
    body = lp(noise(d), 300) * np.exp(-t / (0.05 + 0.08 * size))
    y = sumx((0.7, plunk), (1.0, peak(spray)), (0.5 * size, peak(body)), (0.35, np.concatenate([np.zeros(N(0.08)), patter(d - 0.08, int(10 + 12 * size))])))
    return peak(fade(y, 0.001, 0.05))


def brook(d, level=1.0):
    """flowing river: noisy bed + dense random babbling bubbles; stereo (n, 2)"""
    out = []
    for c in range(2):
        bed = bp(pink(d), 200, 5000) * 0.6 + hp(noise(d), 3000) * 0.12
        bed *= 1 + 0.15 * np.sin(2 * np.pi * 0.17 * T(d) + c * 1.7)
        bab = np.zeros(N(d)); k = 0.0
        while k < d - 0.05:
            b = bubble(_rng.uniform(350, 1100), _rng.uniform(900, 2400), _rng.uniform(0.015, 0.04))
            i = int(k * SR); bab[i:i + len(b)] += b * _rng.uniform(0.05, 0.35); k += _rng.exponential(1 / 70)
        out.append(peak(bed) + 0.5 * peak(bab))
    y = np.stack(out, 1); return y / np.max(np.abs(y)) * level


def rumble(d=1.2, crunch=0.6):
    """the ground grinding apart: low rumble + earthy crunching"""
    t = T(d); env = bump(t / d, 0.4, 0.5)
    low = lp(noise(d), 110, 4) * (1 + 0.4 * np.sin(2 * np.pi * 7 * t))
    cr = np.zeros(N(d)); idx = (_rng.exponential(1 / 45, int(d * 90)).cumsum() * SR).astype(int); idx = idx[idx < N(d)]
    cr[idx] = _rng.uniform(0.3, 1.0, len(idx)); cr = bp(cr, 150, 1400)
    y = sumx((1.0, peak(low) * env), (crunch, peak(cr) * env), (0.4, peak(bp(noise(d), 80, 600)) * env))
    return peak(fade(y, 0.02, 0.1))


def surge(d=1.2):
    """rushing water swell"""
    t = T(d); env = bump(t / d, 0.6, 0.5)
    y = shaped_noise(d, lambda tt: 500 + 2500 * bump(tt / d, 0.6), 2.0, lambda tt: bump(tt / d, 0.6, 0.5))
    return peak(fade(y, 0.02, 0.1))


def thwack(f0=620):
    """axe biting into wood"""
    y = sumx((1.0, wood_knock(f0, 0.22, 0.6, 1.0)), (0.5, wood_knock(f0 * 1.9, 0.08, 0.0, 0.8)), (0.35, metal_hit(1900, 0.25, 0.8, 0.0)))
    return peak(y)


def claps(d=2.0, rate=28, f=(900, 3200)):
    """applause / a small crowd clapping"""
    y = np.zeros(N(d)); idx = (_rng.exponential(1 / rate, int(d * rate * 2)).cumsum() * SR).astype(int); idx = idx[idx < N(d) - N(0.03)]
    for i in idx:
        c = bp(noise(0.03), *f) * np.exp(-T(0.03) / 0.006); y[i:i + len(c)] += c * _rng.uniform(0.3, 1.0)
    y *= bump(T(d) / d, 0.25, 0.4)
    return peak(y)


def chirp_bird(n=3):
    """a little songbird phrase"""
    y = np.zeros(N(0.15 * n + 0.2)); k = 0
    for i in range(n):
        d = _rng.uniform(0.05, 0.11); t = T(d); f0 = _rng.uniform(2800, 4200); f1 = f0 * _rng.uniform(0.7, 1.4)
        f = f0 + (f1 - f0) * t / d + 300 * np.sin(2 * np.pi * 40 * t)
        c = np.sin(2 * np.pi * np.cumsum(f) / SR) * bump(t / d, 0.3, 0.6)
        j = int(k * SR); y[j:j + len(c)] += c; k += d + _rng.uniform(0.02, 0.08)
    return peak(y)


def foot_wood(f0=200): return peak(sumx((1.0, wood_knock(f0, 0.12, 0.6, 0.35)), (0.3, lp(noise(0.05), 900))))
def foot_grass(): return peak(fade(bp(noise(0.09), 300, 3000) * np.exp(-T(0.09) / 0.025), 0.002, 0.02))
