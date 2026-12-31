"""Periodic, gently filtered air noise."""
import array
import math
import random
import sys
import wave
from pathlib import Path


def main():
    rate = 44100
    n = rate * 20
    rng = random.Random(719)
    noise = [rng.uniform(-1, 1) for _ in range(n)]
    samples = array.array("h")
    low = high = soft = 0.0
    # Prime the filters with the actual loop tail.
    for i in range(-rate, n):
        low += .014 * (noise[i] - low)
        high += .09 * (noise[i] - high)
        soft += .04 * (high - low - soft)
        if i >= 0:
            a = math.tau * i / n
            gain = .65 + .17 * math.sin(a) + .12 * math.sin(3*a + .7) + .06 * math.sin(7*a)
            samples.append(round(soft * gain * 2700))
    if sys.byteorder != "little":
        samples.byteswap()
    dest = Path(__file__).parent / "audio" / "Wind.wav"
    dest.parent.mkdir(exist_ok=True)
    with wave.open(str(dest), "wb") as output:
        output.setparams((1, 2, rate, n, "NONE", ""))
        output.writeframes(samples.tobytes())


if __name__ == "__main__":
    main()