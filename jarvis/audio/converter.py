import numpy as np
import soxr


class Converter:
    """Stateful anti-aliased resampling; input mono float32, output s16le/16 kHz."""
    def __init__(self, rate):
        self.rate = rate
        self.resampler = None if rate == 16000 else soxr.ResampleStream(rate, 16000, 1, dtype="float32", quality="HQ")

    def reset(self):
        if self.resampler:
            self.resampler.clear()

    def convert_after(self, samples, timestamp, activation):
        """Admit only complete input frames after activation, before filtering."""
        count = int((timestamp - activation) * self.rate)
        if count <= 0:
            return b"", timestamp
        pcm = self.convert(samples[-count:])
        # SOXR emits variable-size blocks and retains some output until later.
        delay = self.resampler.delay() / 16000 if self.resampler else 0
        return pcm, timestamp - delay

    def convert(self, samples):
        mono = np.asarray(samples, dtype=np.float32).reshape(-1)
        if self.resampler:
            mono = self.resampler.resample_chunk(mono)
        return (np.clip(mono, -1, 1) * 32767).astype("<i2").tobytes()
