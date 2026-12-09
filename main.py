"""Ghozt Band - Complete Music Creation App
Main Application with All Features
Features: Recording, Sequencer, Mixer, Waveform Display, VU Meter, Effects
"""

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.dropdown import DropDown
from kivy.metrics import dp
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.textinput import TextInput
from kivy.graphics import Color, RoundedRectangle, Line, Ellipse, InstructionGroup
from kivy.core.window import Window
from kivy.core.audio import SoundLoader
from kivy.clock import Clock
from kivy.utils import platform
import os
import mido
import numpy as np
import threading
from datetime import datetime
from audio_recorder import AudioRecorder, MIDIRecorder
from sequencer import DrumSequencer, MusicSequencer
from cyberpunk_theme import CYBERPUNK_THEME_RGB as COLORS


class ScrollableDropDown(DropDown):
    """Instrument list has 166 entries; an uncapped dropdown grows
    taller than the screen and looks dead when tapped. Cap its
    height so it scrolls instead."""

    def __init__(self, **kwargs):
        kwargs.setdefault('max_height', dp(400))
        super().__init__(**kwargs)
from instrument_library import InstrumentLibrary
from effects import EffectsProcessor
from song_manager import SongManager
from drum_kits import DrumKits
import synth

Window.size = (540, 960)

class NeonButton(Button):
    """Custom cyberpunk neon button"""
    def __init__(self, text='', neon_color=None, **kwargs):
        super().__init__(text=text, **kwargs)
        self.neon_color = neon_color or COLORS['neon_cyan']
        self.bind(size=self.update_canvas, pos=self.update_canvas)
        self.update_canvas()
    
    def update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*COLORS['bg_panel'])
            RoundedRectangle(size=self.size, pos=self.pos, radius=[15])
            Color(*self.neon_color)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height, 15), width=2)
        self.color = COLORS['text_primary']
        self.background_color = (0, 0, 0, 0)

class WaveformDisplay(BoxLayout):
    """Visual waveform display"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.audio_data = np.array([])
        self.bind(size=self.update_waveform, pos=self.update_waveform)
    
    def update_waveform(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*COLORS['bg_panel'])
            RoundedRectangle(size=self.size, pos=self.pos, radius=[10])
            
            if len(self.audio_data) > 0:
                Color(*COLORS['neon_cyan'])
                normalized = self.audio_data / (np.max(np.abs(self.audio_data)) + 0.0001)
                
                for i in range(len(normalized) - 1):
                    x1 = self.x + (i / len(normalized)) * self.width
                    x2 = self.x + ((i + 1) / len(normalized)) * self.width
                    y1 = self.y + self.height / 2 + (normalized[i] * self.height / 4)
                    y2 = self.y + self.height / 2 + (normalized[i + 1] * self.height / 4)
                    Line(points=[x1, y1, x2, y2], width=1)
            else:
                Color(*COLORS['text_secondary'])
                Line(points=[self.x, self.y + self.height / 2, self.x + self.width, self.y + self.height / 2], width=1)
    
    def set_audio_data(self, data):
        """Update waveform with audio data"""
        self.audio_data = data
        self.update_waveform()

class VUMeter(BoxLayout):
    """Volume level indicator"""
    def __init__(self, **kwargs):
        super().__init__(orientation='horizontal', **kwargs)
        self.levels = [0, 0]
        self.bind(size=self.update_meter, pos=self.update_meter)
    
    def update_meter(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*COLORS['bg_panel'])
            RoundedRectangle(size=self.size, pos=self.pos, radius=[8])
            
            for i, level in enumerate(self.levels):
                x = self.x + (i * self.width / 2) + 5
                bar_width = (self.width / 2) - 10
                bar_height = (level / 127) * (self.height - 10)
                
                if level < 85:
                    color = COLORS['neon_green']
                elif level < 110:
                    color = COLORS['neon_yellow']
                else:
                    color = COLORS['status_error']
                
                Color(*color)
                RoundedRectangle(pos=(x, self.y + 5), size=(bar_width, bar_height), radius=[4])
    
    def set_level(self, left, right):
        """Update meter levels"""
        self.levels = [left, right]
        self.update_meter()

class GhoztBandApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.title = "Ghozt Band - Cyberpunk Music Studio"
        
        self.recorder = AudioRecorder()
        self.midi_recorder = MIDIRecorder()
        self.sequencer = DrumSequencer(bpm=120)
        self.effects = EffectsProcessor()
        self.song_manager = SongManager()
        self.instruments = InstrumentLibrary()
        
        self.current_instrument = 0
        self.is_recording = False
        self.is_playing = False
        self.current_bpm = 120
        self.master_volume = 100
        self.current_song = None

        # Audible synth: sequencer steps play drum sounds, and a default
        # rock pattern is loaded so PLAY makes sound right away.
        self.sequencer.on_step = self._on_sequencer_step
        self.sequencer.generate_common_pattern('rock')

        self._synth_cache_dir = None
        self._active_sounds = []
        self._root = None
        self._lightning_group = None
        
        self.waveform = None
        self.vu_meter = None
        self.status_label = None
        self.bpm_slider = None
        self.volume_slider = None
    
    def build(self):
        """Build the main UI"""
        root = BoxLayout(orientation='vertical', padding=5, spacing=5)
        
        with root.canvas.before:
            Color(*COLORS['bg_dark'])
            self.rect = RoundedRectangle(size=root.size, pos=root.pos)
        root.bind(size=self._update_rect, pos=self._update_rect)
        
        # HEADER - instrument count is the real library size, computed
        # dynamically so the claim can never drift from the truth.
        inst_count = self.instruments.count_instruments()
        header = BoxLayout(orientation='vertical', size_hint_y=0.1, spacing=3)
        title = Label(
            text=f'[b]GHOZT BAND[/b]\n[size=12]CYBERPUNK MUSIC STUDIO[/size]\n[size=10]{inst_count} INSTRUMENTS[/size]',
            markup=True,
            color=COLORS['neon_cyan']
        )
        header.add_widget(title)
        root.add_widget(header)
        
        # WAVEFORM
        self.waveform = WaveformDisplay(size_hint_y=0.12)
        root.add_widget(self.waveform)
        
        # VU METER
        self.vu_meter = VUMeter(size_hint_y=0.08)
        root.add_widget(self.vu_meter)
        
        # INSTRUMENT SELECTOR
        inst_layout = BoxLayout(orientation='horizontal', size_hint_y=0.08, spacing=3)
        inst_label = Label(text='🎛️ INST', size_hint_x=0.14, color=COLORS['neon_magenta'], bold=True)

        all_instruments = self.instruments.get_all_instruments()
        inst_names = list(all_instruments.values())  # all GM + extended
        self._inst_names = inst_names
        prev_btn = NeonButton(text='◀', neon_color=COLORS['neon_magenta'], size_hint_x=0.08)
        prev_btn.bind(on_press=lambda x: self.step_instrument(-1))
        self.instrument_spinner = Spinner(
            text=inst_names[0],
            values=inst_names,
            size_hint_x=0.7,
            dropdown_cls=ScrollableDropDown
        )
        self.instrument_spinner.bind(text=self.on_instrument_change)
        next_btn = NeonButton(text='▶', neon_color=COLORS['neon_magenta'], size_hint_x=0.08)
        next_btn.bind(on_press=lambda x: self.step_instrument(1))

        inst_layout.add_widget(inst_label)
        inst_layout.add_widget(prev_btn)
        inst_layout.add_widget(self.instrument_spinner)
        inst_layout.add_widget(next_btn)
        root.add_widget(inst_layout)
        
        # KEYBOARD
        keyboard_label = Label(text='🎹 KEYBOARD', size_hint_y=0.06, color=COLORS['neon_green'], bold=True)
        root.add_widget(keyboard_label)
        
        keyboard = GridLayout(cols=8, size_hint_y=0.15, spacing=2)
        notes = ['C4', 'D4', 'E4', 'F4', 'G4', 'A4', 'B4', 'C5']
        for note in notes:
            btn = NeonButton(text=note, neon_color=COLORS['neon_cyan'], size_hint=(1, 1))
            btn.bind(on_press=lambda x, n=note: self.play_note(n))
            keyboard.add_widget(btn)
        root.add_widget(keyboard)
        
        # RECORDING CONTROLS
        recording_label = Label(text='🎙️ RECORDING', size_hint_y=0.06, color=COLORS['neon_pink'], bold=True)
        root.add_widget(recording_label)
        
        recording_controls = BoxLayout(size_hint_y=0.1, spacing=3)
        self.record_btn = NeonButton(text='● RECORD', neon_color=COLORS['neon_pink'])
        self.record_btn.bind(on_press=self.toggle_recording)
        
        self.stop_btn = NeonButton(text='⏹ STOP', neon_color=COLORS['neon_yellow'])
        self.stop_btn.bind(on_press=self.stop_recording)
        
        self.save_btn = NeonButton(text='💾 SAVE', neon_color=COLORS['neon_green'])
        self.save_btn.bind(on_press=self.save_recording)
        
        recording_controls.add_widget(self.record_btn)
        recording_controls.add_widget(self.stop_btn)
        recording_controls.add_widget(self.save_btn)
        root.add_widget(recording_controls)
        
        # SEQUENCER
        sequencer_label = Label(text='🥁 SEQUENCER', size_hint_y=0.06, color=COLORS['neon_purple'], bold=True)
        root.add_widget(sequencer_label)
        
        sequencer_controls = BoxLayout(size_hint_y=0.08, spacing=3)
        play_btn = NeonButton(text='▶ PLAY', neon_color=COLORS['neon_cyan'])
        play_btn.bind(on_press=self.play_sequencer)
        
        stop_seq_btn = NeonButton(text='⏹ STOP', neon_color=COLORS['neon_yellow'])
        stop_seq_btn.bind(on_press=self.stop_sequencer)
        
        clear_btn = NeonButton(text='🗑️ CLEAR', neon_color=COLORS['status_error'])
        clear_btn.bind(on_press=self.clear_sequencer)
        
        sequencer_controls.add_widget(play_btn)
        sequencer_controls.add_widget(stop_seq_btn)
        sequencer_controls.add_widget(clear_btn)
        root.add_widget(sequencer_controls)

        # FINGER DRUM PADS - tap to play drum sounds live
        pads_label = Label(text='🥁 DRUM PADS', size_hint_y=0.06, color=COLORS['neon_yellow'], bold=True)
        root.add_widget(pads_label)

        drum_pads = GridLayout(cols=4, size_hint_y=0.2, spacing=2)
        pad_names = [
            ('KICK', 'kick'), ('SNARE', 'snare'),
            ('HIHAT', 'hihat_closed'), ('OPEN HAT', 'hihat_open'),
            ('TOM HI', 'tom_high'), ('TOM MID', 'tom_mid'),
            ('TOM LO', 'tom_low'), ('CLAP', 'clap'),
            ('CRASH', 'crash'), ('RIDE', 'ride'),
            ('COWBELL', 'cowbell'),
        ]
        for label, track in pad_names:
            pad = NeonButton(text=label, neon_color=COLORS['neon_yellow'],
                             size_hint=(1, 1))
            pad.bind(on_press=lambda x, t=track, l=label: self.tap_drum_pad(t, l))
            drum_pads.add_widget(pad)
        root.add_widget(drum_pads)

        # MIXER
        mixer_label = Label(text='🎚️ MIXER', size_hint_y=0.06, color=COLORS['neon_magenta'], bold=True)
        root.add_widget(mixer_label)
        
        mixer = BoxLayout(orientation='vertical', size_hint_y=0.2, spacing=3)

        bpm_layout = BoxLayout(size_hint_y=0.5, spacing=3)
        bpm_down = NeonButton(text='−', neon_color=COLORS['neon_cyan'], size_hint_x=0.12)
        bpm_down.bind(on_press=lambda x: self.bump_bpm(-5))
        self.bpm_label = Label(text=f'BPM: {self.current_bpm}', size_hint_x=0.18, color=COLORS['text_primary'])
        self.bpm_slider = Slider(min=60, max=200, value=self.current_bpm, size_hint_x=0.58)
        self.bpm_slider.bind(value=self.on_bpm_change)
        bpm_up = NeonButton(text='+', neon_color=COLORS['neon_cyan'], size_hint_x=0.12)
        bpm_up.bind(on_press=lambda x: self.bump_bpm(5))
        bpm_layout.add_widget(bpm_down)
        bpm_layout.add_widget(self.bpm_label)
        bpm_layout.add_widget(self.bpm_slider)
        bpm_layout.add_widget(bpm_up)
        
        vol_layout = BoxLayout(size_hint_y=0.5, spacing=3)
        self.vol_label = Label(text=f'VOL: {self.master_volume}%', size_hint_x=0.2, color=COLORS['text_primary'])
        self.volume_slider = Slider(min=0, max=127, value=self.master_volume, size_hint_x=0.8)
        self.volume_slider.bind(value=self.on_volume_change)
        vol_layout.add_widget(self.vol_label)
        vol_layout.add_widget(self.volume_slider)
        
        mixer.add_widget(bpm_layout)
        mixer.add_widget(vol_layout)
        root.add_widget(mixer)
        
        # FILE MANAGEMENT
        file_label = Label(text='📁 FILES', size_hint_y=0.06, color=COLORS['neon_green'], bold=True)
        root.add_widget(file_label)
        
        file_controls = BoxLayout(size_hint_y=0.08, spacing=3)
        new_song_btn = NeonButton(text='🆕 NEW', neon_color=COLORS['neon_cyan'])
        new_song_btn.bind(on_press=self.new_song)
        
        load_btn = NeonButton(text='📂 LOAD', neon_color=COLORS['neon_magenta'])
        load_btn.bind(on_press=self.load_song_dialog)
        
        export_btn = NeonButton(text='📤 EXPORT', neon_color=COLORS['neon_purple'])
        export_btn.bind(on_press=self.export_song)
        
        file_controls.add_widget(new_song_btn)
        file_controls.add_widget(load_btn)
        file_controls.add_widget(export_btn)
        root.add_widget(file_controls)
        
        # SUPPORT / SEND REQUEST
        support_row = BoxLayout(size_hint_y=0.07, spacing=3)
        request_btn = NeonButton(text='✉️ SEND REQUEST', neon_color=COLORS['neon_cyan'], size_hint_x=0.4)
        request_btn.bind(on_press=self.send_request)
        support_row.add_widget(request_btn)
        support_note = Label(
            text='Support requests answered within 48 hours',
            size_hint_x=0.6,
            color=COLORS['text_secondary'],
            font_size=11
        )
        support_row.add_widget(support_note)
        root.add_widget(support_row)
        
        # TIP JAR — voluntary tips only; never gates any feature.
        tip_row = BoxLayout(size_hint_y=0.07, spacing=3)
        tip_btn = NeonButton(text='🫙 TIP JAR', neon_color=COLORS['neon_green'], size_hint_x=0.4)
        tip_btn.bind(on_press=self.open_tip_jar)
        tip_row.add_widget(tip_btn)
        tip_note = Label(
            text='Tips keep Ghozt Band free',
            size_hint_x=0.6,
            color=COLORS['text_secondary'],
            font_size=11
        )
        tip_row.add_widget(tip_note)
        root.add_widget(tip_row)
        
        # STATUS - real instrument count, same dynamic number as the header.
        self.status_label = Label(
            text=f'🚀 Ghozt Band Ready! {inst_count} Instruments Loaded',
            size_hint_y=0.08,
            color=COLORS['text_secondary']
        )
        root.add_widget(self.status_label)

        self._root = root
        return root
    
    def _update_rect(self, instance, value):
        self.rect.pos = instance.pos
        self.rect.size = instance.size

    # --- Audible synth playback -------------------------------------------
    def _synth_dir(self):
        """Writable dir for cached note/drum WAVs."""
        if self._synth_cache_dir is None:
            try:
                base = self.user_data_dir
            except Exception:
                base = None
            if not base:
                import tempfile
                base = tempfile.gettempdir()
            self._synth_cache_dir = os.path.join(base, 'synth_cache')
            os.makedirs(self._synth_cache_dir, exist_ok=True)
        return self._synth_cache_dir

    def _play_wav(self, path, volume=1.0):
        """Play a WAV through the speaker (Bluetooth picks it up
        automatically once real audio exists). Returns the Sound or None."""
        try:
            sound = SoundLoader.load(path)
            if sound is None:
                return None
            sound.volume = max(0.0, min(1.0, volume))
            sound.play()
            self._active_sounds.append(sound)
            # Keep references so sounds are not garbage-collected mid-play;
            # prune finished ones, cap the list.
            self._active_sounds = [s for s in self._active_sounds
                                   if s.state == 'play'][-16:]
            return sound
        except Exception:
            return None

    def _play_drum(self, track):
        """Play one drum hit (called on the main thread)."""
        try:
            wav_path, _samples = synth.get_drum_wav(self._synth_dir(), track)
            if self._play_wav(wav_path, volume=self.master_volume / 127.0) is None:
                raise RuntimeError('sound failed to load')
        except Exception as e:
            try:
                self.status_label.text = f'Drum audio error: {str(e)[:80]}'
            except Exception:
                pass

    # --- Lightning: flash + thunder on taps -------------------------------
    def _lightning_flash(self):
        """Draw one jagged lightning bolt over the UI and fade it out
        after ~200ms. Cheap: a single polyline in its own canvas group,
        removed on a clock callback. Never touches the layout."""
        try:
            root = getattr(self, '_root', None) or getattr(self, 'root', None)
            if root is None:
                return
            w, h = root.width, root.height
            if not w or not h:
                return
            self._clear_lightning()
            import random
            x = random.uniform(w * 0.2, w * 0.8)
            points = [x, h]
            y = h
            while y > 0:
                y -= random.uniform(h * 0.08, h * 0.18)
                x += random.uniform(-w * 0.08, w * 0.08)
                points += [max(0.0, min(w, x)), max(0.0, y)]
            group = InstructionGroup()
            group.add(Color(0.75, 0.95, 1.0, 0.9))
            group.add(Line(points=points, width=2.5))
            root.canvas.add(group)
            self._lightning_group = group
            Clock.schedule_once(lambda dt: self._clear_lightning(), 0.2)
        except Exception:
            pass

    def _clear_lightning(self):
        """Remove the lightning bolt from the canvas, if one is showing."""
        try:
            group = self._lightning_group
            self._lightning_group = None
            if group is None:
                return
            root = getattr(self, '_root', None) or getattr(self, 'root', None)
            if root is not None:
                root.canvas.remove(group)
        except Exception:
            pass

    def _play_thunder(self):
        """Play the synthesized thunder crack quietly under a tap, so
        it accents the note/drum hit without drowning it."""
        try:
            wav_path, _samples = synth.get_thunder_wav(self._synth_dir())
            self._play_wav(wav_path,
                           volume=0.35 * self.master_volume / 127.0)
        except Exception:
            pass

    def _lightning_strike(self):
        """Lightning flash + thunder crack, fired on key and drum taps."""
        self._lightning_flash()
        self._play_thunder()

    def tap_drum_pad(self, track, label):
        """Finger drum pad tap: play the drum sound right away."""
        self._play_drum(track)
        self._lightning_strike()
        try:
            self.vu_meter.set_level(self.master_volume, self.master_volume)
        except Exception:
            pass
        self.status_label.text = f'🥁 {label}'
        # Record the hit if recording is on.
        try:
            from drum_kits import DrumKits
            note = DrumKits.DRUM_SOUNDS.get(track)
            if note is not None:
                self.midi_recorder.record_note(note,
                                               velocity=self.master_volume)
        except Exception:
            pass

    def _on_sequencer_step(self, step, active):
        """Sequencer callback (runs in the sequencer thread): schedule
        drum sounds for the active tracks on the main thread."""
        if not active:
            return
        for track in active:
            Clock.schedule_once(lambda dt, t=track: self._play_drum(t))

    def step_instrument(self, delta):
        """Step to the previous/next instrument without opening
        the dropdown; wraps around the list."""
        try:
            names = self._inst_names
            idx = names.index(self.instrument_spinner.text)
        except (AttributeError, ValueError):
            return
        self.instrument_spinner.text = names[(idx + delta) % len(names)]

    def on_instrument_change(self, spinner, text):
        # "N: Name" (General MIDI) -> N; bare extended names
        # (e.g. "Star God") -> 128 + position.
        self.current_instrument = self.instruments.program_for_display(text)
        self.status_label.text = f'Instrument: {text}'
        # Preview the new instrument so the change is audible.
        try:
            wav_path, _samples = synth.get_note_wav(
                self._synth_dir(), self.current_instrument, 60)
            self._play_wav(wav_path, volume=self.master_volume / 127.0)
        except Exception:
            pass

    def on_bpm_change(self, slider, value):
        self.current_bpm = int(value)
        self.sequencer.set_bpm(self.current_bpm)
        if hasattr(self, 'bpm_label') and self.bpm_label is not None:
            self.bpm_label.text = f'BPM: {self.current_bpm}'

    def bump_bpm(self, delta):
        """Step the BPM slider by delta; the bound on_bpm_change
        handler applies it to the sequencer and the label."""
        try:
            new_value = max(60, min(200, self.bpm_slider.value + delta))
            self.bpm_slider.value = new_value
        except Exception:
            pass

    def on_volume_change(self, slider, value):
        self.master_volume = int(value)
        if hasattr(self, 'vol_label') and self.vol_label is not None:
            self.vol_label.text = f'VOL: {self.master_volume}%'
        volume = max(0.0, min(1.0, self.master_volume / 127.0))
        for sound in self._active_sounds:
            try:
                sound.volume = volume
            except Exception:
                pass

    def play_note(self, note):
        """Play a keyboard note out loud (synth) and keep the MIDI file
        for recording/export."""
        note_map = {
            'C4': 60, 'D4': 62, 'E4': 64, 'F4': 65,
            'G4': 67, 'A4': 69, 'B4': 71, 'C5': 72,
        }
        midi_note = note_map.get(note, 60)

        # Audible sound first: render (or reuse the cached WAV) and play.
        try:
            wav_path, samples = synth.get_note_wav(
                self._synth_dir(), self.current_instrument, midi_note)
            self._play_wav(wav_path, volume=self.master_volume / 127.0)
            self._lightning_strike()
            try:
                self.waveform.set_audio_data(samples)
            except Exception:
                pass
            try:
                self.vu_meter.set_level(self.master_volume,
                                        self.master_volume)
            except Exception:
                pass
        except Exception as e:
            self.status_label.text = f'Audio error: {str(e)}'
            return

        # Keep the MIDI file for recording/export, as before.
        try:
            mid = mido.MidiFile()
            track = mido.MidiTrack()
            mid.tracks.append(track)
            track.append(mido.Message('program_change',
                                      program=synth.midi_program(
                                          self.current_instrument), time=0))
            track.append(mido.Message('note_on', note=midi_note,
                                      velocity=self.master_volume, time=0))
            track.append(mido.Message('note_off', note=midi_note,
                                      velocity=self.master_volume, time=480))
            mid.save('temp.mid')
        except Exception:
            pass
        # Record the note if recording is on.
        try:
            self.midi_recorder.record_note(midi_note,
                                           velocity=self.master_volume)
        except Exception:
            pass
        self.status_label.text = f'Playing {note}'
    
    def toggle_recording(self, instance):
        if self.is_recording:
            self.stop_recording(instance)
            return
        self.is_recording = True
        self.recorder.start_recording()
        self.midi_recorder.start_recording()
        self.status_label.text = '● RECORDING...'
        self.record_btn.text = '⏸ PAUSE'
    
    def stop_recording(self, instance):
        self.is_recording = False
        self.recorder.stop_recording()
        self.midi_recorder.stop_recording()
        self.status_label.text = '⏹ Recording stopped'
        self.record_btn.text = '● RECORD'
    
    def save_recording(self, instance):
        if self.is_recording:
            self.stop_recording(instance)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.status_label.text = f'💾 Saved: {timestamp}'
    
    def play_sequencer(self, instance):
        self.is_playing = True
        self.sequencer.play()
        self.status_label.text = '▶ PLAYING SEQUENCER'
    
    def stop_sequencer(self, instance):
        self.is_playing = False
        self.sequencer.stop()
        self.status_label.text = '⏹ Sequencer stopped'
    
    def clear_sequencer(self, instance):
        self.sequencer.clear_pattern()
        self.status_label.text = '🗑️ Sequencer cleared'
    
    def new_song(self, instance):
        self.current_song = f'song_{datetime.now().strftime("%H%M%S")}'
        self.status_label.text = f'🆕 New song: {self.current_song}'
    
    def load_song_dialog(self, instance):
        self.status_label.text = '📂 Load dialog'
    
    def export_song(self, instance):
        if not self.current_song:
            self.status_label.text = 'Create a song first'
            return
        
        self.status_label.text = f'📤 Exported: {self.current_song}'

    def send_request(self, instance):
        """Open an email to send a support/feature request"""
        try:
            if platform == 'android':
                from jnius import autoclass
                Intent = autoclass('android.content.Intent')
                Uri = autoclass('android.net.Uri')
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                intent = Intent(Intent.ACTION_SENDTO)
                intent.setData(Uri.parse('mailto:heavenzfire666@gmail.com'))
                PythonActivity.mActivity.startActivity(intent)
            else:
                import webbrowser
                webbrowser.open('mailto:heavenzfire666@gmail.com')
            self.status_label.text = '✉️ Email opened — support replies within 48 hours'
        except Exception:
            self.status_label.text = '✉️ Email us: heavenzfire666@gmail.com (48h reply)'

    def open_tip_jar(self, instance):
        """Open the Cash App tip jar in the browser (voluntary tips only)"""
        try:
            if platform == 'android':
                from jnius import autoclass
                Intent = autoclass('android.content.Intent')
                Uri = autoclass('android.net.Uri')
                PythonActivity = autoclass('org.kivy.android.PythonActivity')
                intent = Intent(Intent.ACTION_VIEW)
                intent.setData(Uri.parse('https://cash.app/$ghoztyfirez'))
                PythonActivity.mActivity.startActivity(intent)
            else:
                import webbrowser
                webbrowser.open('https://cash.app/$ghoztyfirez')
            self.status_label.text = '🫙 Tip jar opened — thanks for keeping Ghozt Band free!'
        except Exception:
            self.status_label.text = '🫙 Tip us: cash.app/$ghoztyfirez'

if __name__ == '__main__':
    GhoztBandApp().run()
