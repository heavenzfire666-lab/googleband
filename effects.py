"""GoogleBand Effects Engine - Professional audio effects processing"""
import numpy as np


def _butter_lowpass_sos(cutoff_norm):
    """2nd-order Butterworth lowpass as a single SOS section.

    cutoff_norm is the cutoff as a fraction of the Nyquist frequency
    (0..1), matching scipy.signal.butter(2, Wn, 'low', output='sos').
    Returns an array shaped (1, 6): [b0, b1, b2, 1, a1, a2].
    RBJ biquad cookbook, Q = 1/sqrt(2) for Butterworth response.
    """
    wn = max(1e-6, min(0.999999, float(cutoff_norm)))
    w0 = np.pi * wn
    cos_w0 = np.cos(w0)
    alpha = np.sin(w0) / (2.0 * np.sqrt(2.0))
    b0 = (1.0 - cos_w0) / 2.0
    b1 = 1.0 - cos_w0
    b2 = (1.0 - cos_w0) / 2.0
    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]],
                    dtype=np.float64)


def _sosfilt(sos, x):
    """Apply second-order sections (direct form II transposed).

    Pure-numpy equivalent of scipy.signal.sosfilt for the SOS arrays
    produced by _butter_lowpass_sos.
    """
    x = np.asarray(x, dtype=np.float64)
    y = x.copy()
    for section in sos:
        b0, b1, b2, _a0, a1, a2 = [float(v) for v in section]
        out = np.empty_like(y)
        z1 = 0.0
        z2 = 0.0
        for n in range(len(y)):
            xn = y[n]
            yn = b0 * xn + z1
            z1 = b1 * xn - a1 * yn + z2
            z2 = b2 * xn - a2 * yn
            out[n] = yn
        y = out
    return y

class EffectsProcessor:
    def __init__(self, sample_rate=44100):
        self.sample_rate = sample_rate
        self.effects_chain = []
    
    def reverb(self, audio, room_size=0.8, damping=0.5, wet_level=0.3, dry_level=1.0):
        if len(audio) == 0:
            return audio
        
        comb_delays = [
            int(0.025 * self.sample_rate),
            int(0.027 * self.sample_rate),
            int(0.029 * self.sample_rate),
            int(0.031 * self.sample_rate),
        ]
        
        output = np.zeros_like(audio)
        for delay in comb_delays:
            delayed = np.zeros(len(audio))
            for i in range(len(audio)):
                if i >= delay:
                    delayed[i] = audio[i - delay] * room_size + audio[i] * (1 - room_size)
            output += delayed
        
        result = output * wet_level / len(comb_delays) + audio * dry_level
        return np.clip(result, -1.0, 1.0)
    
    def delay(self, audio, delay_time=0.5, decay=0.6, feedback=0.7):
        delay_samples = int(delay_time * self.sample_rate)
        output = np.concatenate([audio, np.zeros(delay_samples)])
        for i in range(delay_samples, len(output)):
            output[i] += output[i - delay_samples] * feedback * decay
        return np.clip(output[:len(audio)], -1.0, 1.0)
    
    def distortion(self, audio, drive=1.0, tone=0.5):
        driven = audio * drive
        clipped = np.tanh(driven)
        if tone < 1.0:
            sos = _butter_lowpass_sos(tone * 0.5)
            clipped = _sosfilt(sos, clipped)
        return clipped
    
    def chorus(self, audio, rate=1.5, depth=0.002, mix=0.5):
        t = np.arange(len(audio)) / self.sample_rate
        lfo = depth * np.sin(2 * np.pi * rate * t)
        wet = audio * (1.0 + lfo)
        dry = audio
        output = dry * (1 - mix) + wet * mix
        return np.clip(output, -1.0, 1.0)
    
    def compressor(self, audio, threshold=0.5, ratio=4.0, attack=0.005, release=0.1):
        attack_samples = int(attack * self.sample_rate)
        release_samples = int(release * self.sample_rate)
        output = np.zeros_like(audio)
        envelope = 0.0
        for i in range(len(audio)):
            input_level = abs(audio[i])
            if input_level > envelope:
                envelope += (input_level - envelope) / attack_samples
            else:
                envelope -= (envelope - input_level) / release_samples
            if envelope > threshold:
                gain = threshold + (envelope - threshold) / ratio
                gain_reduction = threshold / gain if gain > 0 else 0
            else:
                gain_reduction = 1.0
            output[i] = audio[i] * gain_reduction
        return np.clip(output, -1.0, 1.0)

    def process(self, audio):
        result = np.array(audio, dtype=np.float32)
        for effect in self.effects_chain:
            name = effect['name']
            params = effect['params']
            if name == 'reverb':
                result = self.reverb(result, **params)
            elif name == 'delay':
                result = self.delay(result, **params)
            elif name == 'distortion':
                result = self.distortion(result, **params)
            elif name == 'chorus':
                result = self.chorus(result, **params)
            elif name == 'compressor':
                result = self.compressor(result, **params)
        return result
