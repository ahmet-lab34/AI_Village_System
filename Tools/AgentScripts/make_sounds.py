"""Makes the Warden's placeholder sounds as WAV files (numpy only, no samples from anywhere):
  Tools/Audio/WardenScream.wav - 1.9 s roar: a falling-then-rising sawtooth voice with vibrato, a rough noise
                                 layer and soft clipping
  Tools/Audio/WardenSmash.wav  - 0.9 s ground smash: a low thump that drops in pitch plus a short crack of noise
Run with any Python that has numpy (outside the editor); `13_warden.py sounds` imports them.
"""
import os
import wave

import numpy as np

SR = 44100
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Audio")


def env(n, attack, release):
    e = np.ones(n)
    a, r = int(attack * SR), int(release * SR)
    e[:a] = np.linspace(0.0, 1.0, a)
    e[n - r:] *= np.linspace(1.0, 0.0, r) ** 1.5
    return e


def lowpass(x, k):
    """moving-average low pass, k samples wide"""
    return np.convolve(x, np.ones(k) / k, mode="same")


def save(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.9
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with wave.open(p, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print("wrote", p, "%.2f s" % (len(x) / SR))


def scream(rng):
    d = 1.9
    t = np.arange(int(d * SR)) / SR
    # pitch: 120 Hz swell to 170, then down to 80; 6 Hz vibrato that widens as it goes
    f = np.interp(t, [0.0, 0.35, 1.2, d], [110.0, 170.0, 140.0, 80.0])
    f = f * (1.0 + (0.02 + 0.03 * t / d) * np.sin(2 * np.pi * 6.0 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    voice = np.zeros_like(t)
    for h in range(1, 18):                      # sawtooth, with a formant bump around 700 Hz
        g = (1.0 / h) * (1.0 + 2.5 * np.exp(-((h * 140.0 - 700.0) / 350.0) ** 2))
        voice += g * np.sin(h * ph + rng.uniform(0, 6.28))
    noise = lowpass(rng.standard_normal(len(t)), 6) * (0.35 + 0.25 * np.sin(2 * np.pi * 11.0 * t) ** 2)
    x = (voice + 1.6 * noise) * env(len(t), 0.07, 0.6)
    return np.tanh(2.2 * x)                     # rough, growling edge


def smash(rng):
    d = 0.9
    t = np.arange(int(d * SR)) / SR
    f = 75.0 * np.exp(-t * 2.5) + 35.0
    thump = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.0)
    crack = lowpass(rng.standard_normal(len(t)), 3) * np.exp(-t * 18.0)
    rumble = lowpass(rng.standard_normal(len(t)), 60) * np.exp(-t * 3.0) * 4.0
    return np.tanh(1.8 * (thump + 0.6 * crack + rumble)) * env(len(t), 0.002, 0.3)


def main():
    rng = np.random.default_rng(727)
    save("WardenScream.wav", scream(rng))
    save("WardenSmash.wav", smash(rng))


if __name__ == "__main__":
    main()
