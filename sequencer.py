"""GoogleBand Sequencer - 16-step drum and melody pattern engine.

Pure Python (no Kivy / no audio backend dependency) so it runs on
desktop and inside the Android APK. Playback scheduling is done with
a lightweight thread; actual sound output is left to the caller.
"""

import threading
import time

STEPS = 16

DEFAULT_DRUM_TRACKS = ('kick', 'snare', 'hihat_closed', 'hihat_open',
                       'tom_high', 'tom_mid', 'tom_low', 'clap',
                       'crash', 'ride', 'cowbell')


class DrumSequencer:
    """16-step drum pattern sequencer."""

    def __init__(self, bpm=120, tracks=None):
        self.bpm = bpm
        self.tracks = list(tracks) if tracks else list(DEFAULT_DRUM_TRACKS)
        self.pattern = {track: [0] * STEPS for track in self.tracks}
        self.current_step = 0
        self.is_playing = False
        self._play_thread = None
        self._stop_event = threading.Event()
        self.on_step = None  # optional callback(step, active_tracks)

    def set_bpm(self, bpm):
        """Set tempo in beats per minute."""
        self.bpm = int(bpm)

    def get_bpm(self):
        return self.bpm

    def set_step(self, track, step, value=1):
        if track in self.pattern and 0 <= step < STEPS:
            self.pattern[track][step] = 1 if value else 0

    def toggle_step(self, track, step):
        if track in self.pattern and 0 <= step < STEPS:
            self.pattern[track][step] ^= 1
            return self.pattern[track][step]
        return 0

    def get_pattern(self, track=None):
        if track is not None:
            return list(self.pattern.get(track, [0] * STEPS))
        return {t: list(p) for t, p in self.pattern.items()}

    def set_pattern(self, track, steps):
        if track in self.pattern:
            self.pattern[track] = [1 if s else 0 for s in list(steps)[:STEPS]]
            while len(self.pattern[track]) < STEPS:
                self.pattern[track].append(0)

    def clear_pattern(self, track=None):
        """Clear one track, or the whole pattern when track is None."""
        if track is None:
            for t in self.pattern:
                self.pattern[t] = [0] * STEPS
        elif track in self.pattern:
            self.pattern[track] = [0] * STEPS
        self.current_step = 0

    def generate_common_pattern(self, name='rock'):
        """Load a built-in pattern ('rock', 'hiphop', 'jazz', 'pop', 'latin').

        DrumKits stores patterns as e.g. 'rock_4x4'; accept the short
        name too, plus any key that starts with the given name.
        """
        try:
            from drum_kits import DrumKits
            preset = DrumKits.get_pattern(name)
            if preset is None:
                preset = DrumKits.get_pattern(name + '_4x4')
            if preset is None:
                for key, value in DrumKits.DRUM_PATTERNS.items():
                    if key.startswith(name):
                        preset = value
                        break
            if preset:
                self.clear_pattern()
                for track, steps in preset.items():
                    if track in self.pattern:
                        self.set_pattern(track, steps)
                return True
        except Exception:
            pass
        return False

    def step_duration(self):
        # 16th notes: 4 steps per beat
        return 60.0 / self.bpm / 4.0

    def _run(self):
        while not self._stop_event.is_set():
            active = [t for t in self.tracks
                      if self.pattern[t][self.current_step]]
            if self.on_step is not None:
                try:
                    self.on_step(self.current_step, active)
                except Exception:
                    pass
            self.current_step = (self.current_step + 1) % STEPS
            self._stop_event.wait(self.step_duration())

    def play(self):
        if self.is_playing:
            return
        self.is_playing = True
        self._stop_event.clear()
        self._play_thread = threading.Thread(target=self._run, daemon=True)
        self._play_thread.start()

    def stop(self):
        self.is_playing = False
        self._stop_event.set()
        if self._play_thread is not None:
            self._play_thread.join(timeout=1.0)
            self._play_thread = None
        self.current_step = 0


class MusicSequencer:
    """16-step melody pattern sequencer (note numbers per step)."""

    def __init__(self, bpm=120):
        self.bpm = bpm
        # steps hold (note, velocity) or None
        self.pattern = [None] * STEPS
        self.current_step = 0
        self.is_playing = False
        self._play_thread = None
        self._stop_event = threading.Event()
        self.on_step = None  # optional callback(step, note)

    def set_bpm(self, bpm):
        self.bpm = int(bpm)

    def get_bpm(self):
        return self.bpm

    def add_note(self, step, note, velocity=90):
        if 0 <= step < STEPS:
            self.pattern[step] = (int(note), int(velocity))

    def remove_note(self, step):
        if 0 <= step < STEPS:
            self.pattern[step] = None

    def get_pattern(self):
        return list(self.pattern)

    def clear_pattern(self):
        self.pattern = [None] * STEPS
        self.current_step = 0

    def step_duration(self):
        return 60.0 / self.bpm / 4.0

    def _run(self):
        while not self._stop_event.is_set():
            note = self.pattern[self.current_step]
            if self.on_step is not None:
                try:
                    self.on_step(self.current_step, note)
                except Exception:
                    pass
            self.current_step = (self.current_step + 1) % STEPS
            self._stop_event.wait(self.step_duration())

    def play(self):
        if self.is_playing:
            return
        self.is_playing = True
        self._stop_event.clear()
        self._play_thread = threading.Thread(target=self._run, daemon=True)
        self._play_thread.start()

    def stop(self):
        self.is_playing = False
        self._stop_event.set()
        if self._play_thread is not None:
            self._play_thread.join(timeout=1.0)
            self._play_thread = None
        self.current_step = 0
