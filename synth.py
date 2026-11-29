"""Ghozt Band synthesizer - pure-Python audible sound engine.

Renders General MIDI notes and drum hits to 16-bit mono WAV files with
numpy, played back through Kivy's SoundLoader (SDL2_mixer on Android,
which routes to the speaker and to Bluetooth automatically).

No native dependencies beyond numpy, so it works on desktop and Android.
No Kivy import here on purpose, so this module can be smoke-tested
headless: render a note and check the samples are not silent.
"""

import os
import wave
import zlib

import numpy as np

SR = 22050  # sample rate: half the CPU of 44.1k, plenty for synth tones
PEAK = 0.85  # normalize renders to this peak so nothing clips

# Extended instruments live past the 128 General MIDI programs.
# Star God is the first one (program 128), Norwegian Horn next (129).
STAR_GOD_PROGRAM = 128
NORWEGIAN_HORN_PROGRAM = 129

# Closest General MIDI sound for each extended instrument, for the
# MIDI files (which only allow programs 0-127).
_MIDI_FALLBACK = {STAR_GOD_PROGRAM: 88, NORWEGIAN_HORN_PROGRAM: 60}


def midi_program(program):
    """Program number to write into MIDI files (must be 0-127).

    Extended instruments have no GM slot, so they map to the closest
    General MIDI sound: Pad 1 (new age) for Star God, French Horn
    for Norwegian Horn, Pad 1 for the rest.
    """
    program = int(program)
    if program < 128:
        return program
    return _MIDI_FALLBACK.get(program, 88)

# GM family index -> timbre. harmonics are (multiple, amplitude).
# attack/decay/sustain shape the envelope; vib is vibrato rate in Hz
# (0 = none); detune adds a second slightly sharp oscillator.
_TIMBRES = {
    0: {'harm': [(1, 1.0), (2, 0.55), (3, 0.32), (4, 0.18), (5, 0.09)],
        'attack': 0.005, 'decay': 0.55, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},   # piano
    1: {'harm': [(1, 1.0), (2.76, 0.5), (5.4, 0.25), (8.9, 0.1)],
        'attack': 0.002, 'decay': 0.35, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},   # chromatic perc / bell
    2: {'harm': [(1, 1.0), (2, 0.7), (3, 0.55), (4, 0.35), (5, 0.2)],
        'attack': 0.02, 'decay': 2.0, 'sustain': 0.75, 'vib': 0.0, 'detune': 0.0},    # organ
    3: {'harm': [(1, 1.0), (2, 0.45), (3, 0.25), (4, 0.12)],
        'attack': 0.003, 'decay': 0.4, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},    # guitar (plucked)
    4: {'harm': [(1, 1.0), (2, 0.4), (3, 0.15)],
        'attack': 0.005, 'decay': 0.5, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},    # bass
    5: {'harm': [(1, 1.0), (2, 0.65), (3, 0.45), (4, 0.3), (5, 0.18), (6, 0.1)],
        'attack': 0.18, 'decay': 1.2, 'sustain': 0.7, 'vib': 5.5, 'detune': 0.004},   # strings
    6: {'harm': [(1, 1.0), (2, 0.7), (3, 0.5), (4, 0.35), (5, 0.2)],
        'attack': 0.15, 'decay': 1.5, 'sustain': 0.75, 'vib': 5.0, 'detune': 0.006},  # ensemble
    7: {'harm': [(1, 1.0), (2, 0.8), (3, 0.6), (4, 0.45), (5, 0.3), (6, 0.18)],
        'attack': 0.07, 'decay': 0.8, 'sustain': 0.55, 'vib': 5.0, 'detune': 0.0},    # brass
    8: {'harm': [(1, 1.0), (3, 0.45), (5, 0.25), (7, 0.12)],
        'attack': 0.05, 'decay': 0.9, 'sustain': 0.6, 'vib': 4.5, 'detune': 0.0},     # reed (square-ish)
    9: {'harm': [(1, 1.0), (2, 0.25), (3, 0.08)],
        'attack': 0.06, 'decay': 1.0, 'sustain': 0.7, 'vib': 4.0, 'detune': 0.0},     # pipe / flute
    10: {'harm': [(1, 1.0), (2, 0.85), (3, 0.65), (4, 0.45), (5, 0.3), (6, 0.18)],
        'attack': 0.005, 'decay': 0.7, 'sustain': 0.5, 'vib': 6.0, 'detune': 0.0},    # lead
    11: {'harm': [(1, 1.0), (2, 0.6), (3, 0.4), (4, 0.25)],
        'attack': 0.45, 'decay': 2.0, 'sustain': 0.8, 'vib': 4.0, 'detune': 0.008},   # pad
    12: {'harm': [(1, 1.0), (1.5, 0.5), (2.2, 0.35), (3.1, 0.2)],
        'attack': 0.3, 'decay': 1.8, 'sustain': 0.7, 'vib': 3.0, 'detune': 0.01},     # FX
    13: {'harm': [(1, 1.0), (2, 0.5), (3, 0.3), (4, 0.15)],
        'attack': 0.003, 'decay': 0.3, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},    # ethnic (plucked)
    14: {'harm': [(1, 1.0), (2, 0.4)],
        'attack': 0.002, 'decay': 0.12, 'sustain': 0.0, 'vib': 0.0, 'detune': 0.0},   # percussive (short)
    15: {'harm': [(1, 1.0), (1.7, 0.6), (2.9, 0.3)],
        'attack': 0.1, 'decay': 0.9, 'sustain': 0.3, 'vib': 2.0, 'detune': 0.01},     # sound effects
}

GM_FAMILY_NAMES = (
    'Piano', 'Chromatic Perc', 'Organ', 'Guitar', 'Bass', 'Strings',
    'Ensemble', 'Brass', 'Reed', 'Pipe', 'Lead', 'Pad', 'FX',
    'Ethnic', 'Percussive', 'Sound FX',
)


def midi_to_freq(midi_note):
    """MIDI note number -> frequency in Hz (A4 = 69 = 440 Hz)."""
    return 440.0 * (2.0 ** ((int(midi_note) - 69) / 12.0))


def gm_family(program):
    """General MIDI program number (0-127) -> family index (0-15)."""
    return max(0, min(15, int(program) // 8))


def _envelope(n, attack, decay, sustain, release=0.12):
    """Attack ramp + exponential decay to sustain + release fade."""
    t = np.arange(n) / SR
    env = np.ones(n)
    a = int(attack * SR)
    if a > 0:
        env[:a] = np.linspace(0.0, 1.0, a)
        td = t[a:] - attack
        env[a:] = sustain + (1.0 - sustain) * np.exp(-td / max(decay, 0.01))
    else:
        env = sustain + (1.0 - sustain) * np.exp(-t / max(decay, 0.01))
    r = int(release * SR)
    if r > 0 and r < n:
        env[-r:] *= np.linspace(1.0, 0.0, r)
    return env


def _normalize(samples):
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak > 0:
        samples = samples / peak * PEAK
    return samples.astype(np.float32)


def render_note(program, midi_note, duration=1.4):
    """Render one GM note to float32 samples in [-1, 1]."""
    program = int(program)
    if program == STAR_GOD_PROGRAM:
        return _render_star_god(midi_note, duration)
    if program == NORWEGIAN_HORN_PROGRAM:
        return _render_norwegian_horn(midi_note, duration)
    if program >= 128:
        # Other extended instruments fall back to the Pad family.
        program = 88
    freq = midi_to_freq(midi_note)
    timbre = _TIMBRES[gm_family(program)]
    n = int(duration * SR)
    t = np.arange(n) / SR

    # Instantaneous frequency with vibrato, integrated to phase.
    if timbre['vib']:
        freqs = freq * (1.0 + 0.006 * np.sin(2.0 * np.pi * timbre['vib'] * t))
    else:
        freqs = np.full(n, freq)
    phase = 2.0 * np.pi * np.cumsum(freqs) / SR

    sig = np.zeros(n)
    for mult, amp in timbre['harm']:
        sig += amp * np.sin(mult * phase)
    if timbre['detune']:
        phase2 = phase * (1.0 + timbre['detune'])
        for mult, amp in timbre['harm']:
            sig += 0.5 * amp * np.sin(mult * phase2)

    sig *= _envelope(n, timbre['attack'], timbre['decay'], timbre['sustain'])
    return _normalize(sig)


def _render_star_god(midi_note, duration=1.4):
    """Star God: a celestial synth pad - shimmering, spacey, high
    and bright. Bright harmonic stack with the highs emphasized, a
    detuned chorus voice, and a slow-tremolo sparkle partial an octave
    pair up, under a long slow-attack envelope."""
    freq = midi_to_freq(midi_note)
    n = int(duration * SR)
    t = np.arange(n) / SR

    # Slow celestial vibrato.
    freqs = freq * (1.0 + 0.004 * np.sin(2.0 * np.pi * 4.0 * t))
    phase = 2.0 * np.pi * np.cumsum(freqs) / SR

    # Bright stack: sub-octave for body, highs emphasized.
    harm = [(0.5, 0.25), (1, 0.6), (2, 0.9), (3, 1.0),
            (4, 0.75), (5, 0.5), (6, 0.35), (8, 0.25)]
    sig = np.zeros(n)
    for mult, amp in harm:
        sig += amp * np.sin(mult * phase)
    # Detuned second voice (chorus shimmer).
    phase2 = phase * 1.004
    for mult, amp in harm:
        sig += 0.4 * amp * np.sin(mult * phase2)
    # High sparkle partial with a slow tremolo.
    sparkle = 0.18 * np.sin(2.0 * np.pi * freq * 4.02 * t + 0.5)
    sparkle *= 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.7 * t)
    sig += sparkle

    # Long slow-attack celestial envelope, high sustain.
    sig *= _envelope(n, attack=0.5, decay=2.0, sustain=0.8)
    return _normalize(sig)


def _render_norwegian_horn(midi_note, duration=1.4):
    """Norwegian Horn: a traditional lur / bukkehorn - long, warm and
    hollow. A hollow bore favours the odd partials (a strong 3rd), the
    tone swells slowly and sustains, with a breath of wooden noise and
    a gentle vibrato like a player holding a long note."""
    freq = midi_to_freq(midi_note)
    n = int(duration * SR)
    t = np.arange(n) / SR

    # Gentle vibrato, like a held horn note.
    freqs = freq * (1.0 + 0.004 * np.sin(2.0 * np.pi * 4.5 * t))
    phase = 2.0 * np.pi * np.cumsum(freqs) / SR

    # Hollow bore: fundamental strong, 3rd partial prominent,
    # even partials kept low.
    harm = [(1, 1.0), (2, 0.35), (3, 0.6), (4, 0.18),
            (5, 0.3), (6, 0.08), (7, 0.12)]
    sig = np.zeros(n)
    for mult, amp in harm:
        sig += amp * np.sin(mult * phase)
    # Breath of the wooden bore: soft lowpassed noise (seeded per note
    # so each pitch breathes a little differently).
    rng = np.random.default_rng(129 * 1000 + int(midi_note))
    noise = rng.standard_normal(n)
    kernel = np.ones(32) / 32.0
    breath = np.convolve(noise, kernel, mode='same')
    sig += 0.06 * breath

    # Long swell: slow attack, high sustain.
    sig *= _envelope(n, attack=0.25, decay=1.5, sustain=0.75)
    return _normalize(sig)


def _noise(n, seed):
    rng = np.random.default_rng(seed)
    return rng.standard_normal(n)


def _highpass(x):
    """Crude highpass: first difference (kills low frequencies)."""
    return np.concatenate(([0.0], np.diff(x)))


def _tone_drop(f_start, f_end, n, tau):
    """Sine whose pitch falls exponentially from f_start to f_end."""
    t = np.arange(n) / SR
    freqs = f_end + (f_start - f_end) * np.exp(-t / tau)
    phase = 2.0 * np.pi * np.cumsum(freqs) / SR
    return np.sin(phase)


def render_drum(track):
    """Render one drum hit to float32 samples in [-1, 1]."""
    seed = zlib.crc32(track.encode('utf-8')) & 0xFFFFFFFF
    if track == 'kick':
        n = int(0.28 * SR)
        t = np.arange(n) / SR
        sig = _tone_drop(150.0, 42.0, n, 0.03) * np.exp(-t / 0.09)
    elif track == 'snare':
        n = int(0.20 * SR)
        t = np.arange(n) / SR
        sig = (0.7 * _noise(n, seed) * np.exp(-t / 0.08)
               + 0.6 * np.sin(2.0 * np.pi * 185.0 * t) * np.exp(-t / 0.05))
    elif track in ('hihat_closed', 'hihat_open'):
        dur = 0.06 if track == 'hihat_closed' else 0.35
        tau = 0.015 if track == 'hihat_closed' else 0.09
        n = int(dur * SR)
        t = np.arange(n) / SR
        sig = _highpass(_noise(n, seed)) * np.exp(-t / tau)
    elif track in ('tom_high', 'tom_mid', 'tom_low'):
        start, end = {'tom_high': (210.0, 130.0),
                      'tom_mid': (170.0, 105.0),
                      'tom_low': (135.0, 85.0)}[track]
        n = int(0.22 * SR)
        t = np.arange(n) / SR
        sig = _tone_drop(start, end, n, 0.05) * np.exp(-t / 0.08)
    elif track == 'clap':
        n = int(0.14 * SR)
        t = np.arange(n) / SR
        sig = np.zeros(n)
        for off in (0.0, 0.012, 0.024):
            o = int(off * SR)
            burst = _noise(n - o, seed + o) * np.exp(-(t[o:]) / 0.02)
            sig[o:] += burst
        sig = _highpass(sig)
    elif track == 'crash':
        n = int(0.9 * SR)
        t = np.arange(n) / SR
        sig = _highpass(_noise(n, seed)) * np.exp(-t / 0.25)
    elif track == 'ride':
        n = int(0.6 * SR)
        t = np.arange(n) / SR
        sig = (_highpass(_noise(n, seed)) * np.exp(-t / 0.15)
               + 0.3 * np.sin(2.0 * np.pi * 3100.0 * t) * np.exp(-t / 0.2)
               + 0.2 * np.sin(2.0 * np.pi * 4200.0 * t) * np.exp(-t / 0.2))
    elif track == 'cowbell':
        n = int(0.18 * SR)
        t = np.arange(n) / SR
        sig = (np.tanh(2.0 * np.sin(2.0 * np.pi * 540.0 * t))
               + np.tanh(2.0 * np.sin(2.0 * np.pi * 845.0 * t))) * np.exp(-t / 0.05)
    else:
        # Unknown track: fall back to a short kick-ish thump.
        n = int(0.15 * SR)
        t = np.arange(n) / SR
        sig = _tone_drop(120.0, 60.0, n, 0.03) * np.exp(-t / 0.06)
    return _normalize(sig)


def render_thunder(duration=0.9):
    """Render a thunder crack: a sharp noise crack up front over a
    low rumbling tail with exponential decay. Seeded, so every
    strike sounds the same."""
    seed = zlib.crc32(b'thunder') & 0xFFFFFFFF
    n = int(duration * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    # Sharp crack at the strike: highpassed noise, gone in ~30ms.
    crack = _highpass(noise) * np.exp(-t / 0.03)
    # Low rumble: heavily smoothed noise, decaying over ~350ms.
    kernel = np.ones(64) / 64.0
    rumble = np.convolve(noise, kernel, mode='same')
    sig = 0.9 * crack + 1.0 * rumble * np.exp(-t / 0.35)
    return _normalize(sig)


def save_wav(path, samples, sr=SR):
    """Write float32 samples in [-1, 1] as a 16-bit mono WAV."""
    data = np.clip(samples, -1.0, 1.0)
    pcm = (data * 32767).astype('<i2')
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# --- Cached WAV files (render once, reuse) -------------------------------

_note_cache = {}
_drum_cache = {}


def get_note_wav(cache_dir, program, midi_note):
    """Return (wav_path, samples) for a GM note, rendering once and
    caching the WAV on disk so repeat taps play instantly."""
    key = (int(program), int(midi_note))
    if key in _note_cache:
        return _note_cache[key]
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, 'note_%d_%d.wav' % key)
    if os.path.exists(path):
        with wave.open(path, 'rb') as wf:
            frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype='<i2').astype(np.float32) / 32767.0
    else:
        samples = render_note(*key)
        save_wav(path, samples)
    if len(_note_cache) >= 128:
        _note_cache.pop(next(iter(_note_cache)))
    _note_cache[key] = (path, samples)
    return path, samples


def get_drum_wav(cache_dir, track):
    """Return (wav_path, samples) for a drum track, rendered once."""
    if track in _drum_cache:
        return _drum_cache[track]
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, 'drum_%s.wav' % track)
    if os.path.exists(path):
        with wave.open(path, 'rb') as wf:
            frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype='<i2').astype(np.float32) / 32767.0
    else:
        samples = render_drum(track)
        save_wav(path, samples)
    if len(_drum_cache) >= 32:
        _drum_cache.pop(next(iter(_drum_cache)))
    _drum_cache[track] = (path, samples)
    return path, samples


_thunder_cache = {}


def get_thunder_wav(cache_dir):
    """Return (wav_path, samples) for the thunder crack, rendered once."""
    if 'thunder' in _thunder_cache:
        return _thunder_cache['thunder']
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, 'thunder.wav')
    if os.path.exists(path):
        with wave.open(path, 'rb') as wf:
            frames = wf.readframes(wf.getnframes())
        samples = np.frombuffer(frames, dtype='<i2').astype(np.float32) / 32767.0
    else:
        samples = render_thunder()
        save_wav(path, samples)
    _thunder_cache['thunder'] = (path, samples)
    return path, samples
