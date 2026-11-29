"""Ghozt Band Audio Recorder - Microphone + MIDI recording.

PyAudio is optional: on Android it is not available, so the recorder
gracefully degrades (start/stop still work, saving writes a valid WAV
of whatever was captured, silence if no mic backend exists).
Only the Python standard library + numpy + mido are required.
"""

import os
import threading
import time
import wave
from datetime import datetime

import numpy as np

try:
    import pyaudio
    _HAVE_PYAUDIO = True
except Exception:
    pyaudio = None
    _HAVE_PYAUDIO = False


class AudioRecorder:
    """Record audio from the microphone (when a backend exists)."""

    def __init__(self, sample_rate=44100, channels=1, chunk=1024):
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk = chunk
        self.is_recording = False
        self.frames = []          # list of bytes (int16 PCM)
        self._stream = None
        self._pa = None
        self._thread = None
        self._stop_event = threading.Event()

    def start_recording(self):
        """Begin recording. Safe to call even without a mic backend."""
        if self.is_recording:
            return
        self.frames = []
        self.is_recording = True
        self._stop_event.clear()
        if _HAVE_PYAUDIO:
            try:
                self._pa = pyaudio.PyAudio()
                self._stream = self._pa.open(
                    format=pyaudio.paInt16,
                    channels=self.channels,
                    rate=self.sample_rate,
                    input=True,
                    frames_per_buffer=self.chunk,
                )
                self._thread = threading.Thread(target=self._capture, daemon=True)
                self._thread.start()
            except Exception:
                # No mic / permission denied: keep flag set, capture silence.
                self._stream = None
                self._pa = None

    def _capture(self):
        while not self._stop_event.is_set():
            try:
                data = self._stream.read(self.chunk, exception_on_overflow=False)
                self.frames.append(data)
            except Exception:
                break

    def stop_recording(self):
        """Stop recording."""
        if not self.is_recording:
            return
        self.is_recording = False
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None

    def get_audio_data(self):
        """Return captured audio as a float32 numpy array in [-1, 1]."""
        if not self.frames:
            return np.array([], dtype=np.float32)
        pcm = np.frombuffer(b''.join(self.frames), dtype=np.int16)
        return pcm.astype(np.float32) / 32768.0

    def save_recording(self, filename=None, directory='recordings'):
        """Write the captured audio to a WAV file. Returns the path."""
        if filename is None:
            filename = 'recording_%s.wav' % datetime.now().strftime('%Y%m%d_%H%M%S')
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, filename)
        data = self.get_audio_data()
        pcm16 = (np.clip(data, -1.0, 1.0) * 32767).astype(np.int16)
        with wave.open(path, 'wb') as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm16.tobytes())
        return path


class MIDIRecorder:
    """Record note events into a MIDI file (uses mido)."""

    def __init__(self):
        self.is_recording = False
        self.events = []  # list of (note, velocity, duration_ticks)
        self._start_time = None

    def start_recording(self):
        self.events = []
        self.is_recording = True
        self._start_time = time.time()

    def stop_recording(self):
        self.is_recording = False

    def record_note(self, note, velocity=90, duration=480):
        if self.is_recording:
            self.events.append((int(note), int(velocity), int(duration)))

    def get_events(self):
        return list(self.events)

    def save(self, filename=None, directory='recordings'):
        """Write the recorded notes to a MIDI file. Returns the path."""
        import mido
        if filename is None:
            filename = 'midi_%s.mid' % datetime.now().strftime('%Y%m%d_%H%M%S')
        os.makedirs(directory, exist_ok=True)
        path = os.path.join(directory, filename)
        mid = mido.MidiFile()
        track = mido.MidiTrack()
        mid.tracks.append(track)
        for note, velocity, duration in self.events:
            track.append(mido.Message('note_on', note=note,
                                      velocity=velocity, time=0))
            track.append(mido.Message('note_off', note=note,
                                      velocity=velocity, time=duration))
        mid.save(path)
        return path
