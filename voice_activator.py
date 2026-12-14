"""
Voz Livre
---------
Automatically holds a key (your League of Legends push-to-talk bind)
while the microphone picks up your voice, and releases it after a short
"hangover" of silence so the end of your words is not cut off.

Windows only. Dependency: sounddevice (pip install sounddevice).
"""
import array
import ctypes
import json
import math
import os
import sys
import threading
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk

if sys.platform != "win32":
    raise SystemExit("This app only works on Windows (run it with Windows Python, not WSL).")

import sounddevice as sd

# ---------------------------------------------------------------------------
# Key injection via SendInput using scancodes (games read scancodes, not VKs)
# ---------------------------------------------------------------------------
user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
ULONG_PTR = wintypes.WPARAM


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT

# name -> (set 1 scancode, is extended key?)
KEYS = {
    "F13": (0x64, False), "F14": (0x65, False), "F15": (0x66, False), "F16": (0x67, False),
    "F17": (0x68, False), "F18": (0x69, False), "F19": (0x6A, False), "F20": (0x6B, False),
    "F21": (0x6C, False), "F22": (0x6D, False), "F23": (0x6E, False), "F24": (0x76, False),
    "Scroll Lock": (0x46, False),
    "Insert": (0x52, True), "Home": (0x47, True), "Page Up": (0x49, True),
    "Delete": (0x53, True), "End": (0x4F, True), "Page Down": (0x51, True),
    "Numpad 0": (0x52, False), "Numpad 1": (0x4F, False), "Numpad 2": (0x50, False),
    "Numpad 3": (0x51, False), "Numpad 4": (0x4B, False), "Numpad 5": (0x4C, False),
    "Numpad 6": (0x4D, False), "Numpad 7": (0x47, False), "Numpad 8": (0x48, False),
    "Numpad 9": (0x49, False), "Numpad +": (0x4E, False), "Numpad -": (0x4A, False),
    "Numpad *": (0x37, False), "Numpad /": (0x35, True),
}


def send_key(name: str, up: bool) -> None:
    scan, extended = KEYS[name]
    flags = KEYEVENTF_SCANCODE
    if extended:
        flags |= KEYEVENTF_EXTENDEDKEY
    if up:
        flags |= KEYEVENTF_KEYUP
    inp = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0))
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


# ---------------------------------------------------------------------------
# Voice detector (noise gate with attack + hangover)
# ---------------------------------------------------------------------------
class VoiceGate:
    def __init__(self):
        self.lock = threading.Lock()
        self.enabled = True
        self.key = "Delete"
        self.threshold_db = -40.0
        self.hangover_s = 0.40
        self.attack_blocks = 2          # consecutive 10 ms blocks above threshold needed to trigger
        self.level_db = -100.0
        self.pressed = False
        self._above = 0
        self._last_voice = 0.0

    def _press(self):
        if not self.pressed:
            send_key(self.key, up=False)
            self.pressed = True

    def _release(self):
        if self.pressed:
            send_key(self.key, up=True)
            self.pressed = False

    def set_key(self, name: str):
        with self.lock:
            was = self.pressed
            self._release()
            self.key = name
            if was and self.enabled:
                self._press()

    def set_enabled(self, value: bool):
        with self.lock:
            self.enabled = value
            if not value:
                self._release()

    def release(self):
        with self.lock:
            self._release()

    def process(self, level_db: float):
        now = time.monotonic()
        with self.lock:
            self.level_db = level_db
            if not self.enabled:
                return
            if level_db >= self.threshold_db:
                self._above += 1
                if self._above >= self.attack_blocks:
                    self._last_voice = now
                    self._press()
            else:
                self._above = 0
            if self.pressed and now - self._last_voice > self.hangover_s:
                self._release()


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
class MicListener:
    def __init__(self, gate: VoiceGate):
        self.gate = gate
        self.stream = None

    def start(self, device=None):
        self.stop()
        info = sd.query_devices(device, "input")
        sr = int(info["default_samplerate"])
        block = max(1, sr // 100)  # 10 ms

        def callback(indata, frames, time_info, status):
            samples = array.array("h")
            samples.frombytes(bytes(indata))
            if not samples:
                return
            acc = 0
            for s in samples:
                acc += s * s
            rms = math.sqrt(acc / len(samples)) / 32768.0
            db = 20 * math.log10(rms) if rms > 1e-6 else -120.0
            self.gate.process(db)

        self.stream = sd.RawInputStream(device=device, samplerate=sr, blocksize=block,
                                        channels=1, dtype="int16", callback=callback,
                                        latency="low")
        self.stream.start()
        return info["name"]

    def stop(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            finally:
                self.stream = None
        self.gate.release()


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
_BASE_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
CONFIG_PATH = os.path.join(_BASE_DIR, "config.json")


def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------
class App:
    METER_MIN, METER_MAX = -80.0, 0.0

    def __init__(self, root: tk.Tk):
        self.root = root
        self.gate = VoiceGate()
        self.mic = MicListener(self.gate)
        cfg = load_config()

        root.title("Voz Livre")
        root.resizable(False, False)
        root.attributes("-topmost", False)
        pad = {"padx": 8, "pady": 4}
        frm = ttk.Frame(root, padding=10)
        frm.grid()

        # Microphone
        ttk.Label(frm, text="Microphone:").grid(row=0, column=0, sticky="w", **pad)
        self.devices = [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                        if d["max_input_channels"] > 0 and d["hostapi"] == sd.default.hostapi]
        if not self.devices:
            self.devices = [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                            if d["max_input_channels"] > 0]
        names = ["(Windows default)"] + [n for _, n in self.devices]
        self.dev_var = tk.StringVar(value=cfg.get("device", names[0]))
        if self.dev_var.get() not in names:
            self.dev_var.set(names[0])
        dev_cb = ttk.Combobox(frm, textvariable=self.dev_var, values=names, state="readonly", width=42)
        dev_cb.grid(row=0, column=1, columnspan=2, sticky="we", **pad)
        dev_cb.bind("<<ComboboxSelected>>", lambda e: self.restart_mic())

        # Key
        ttk.Label(frm, text="Key (LoL bind):").grid(row=1, column=0, sticky="w", **pad)
        self.key_var = tk.StringVar(value=cfg.get("key", "Delete"))
        if self.key_var.get() not in KEYS:
            self.key_var.set("Delete")
        key_cb = ttk.Combobox(frm, textvariable=self.key_var, values=list(KEYS), state="readonly", width=14)
        key_cb.grid(row=1, column=1, sticky="w", **pad)
        key_cb.bind("<<ComboboxSelected>>", lambda e: (self.gate.set_key(self.key_var.get()), self.persist()))
        self.bind_btn = ttk.Button(frm, text="Send key in 3s", command=self.bind_helper)
        self.bind_btn.grid(row=1, column=2, sticky="e", **pad)

        # Level meter
        self.canvas = tk.Canvas(frm, width=420, height=26, bg="#1e1e1e", highlightthickness=0)
        self.canvas.grid(row=2, column=0, columnspan=3, **pad)
        self.bar = self.canvas.create_rectangle(0, 0, 0, 26, fill="#3a7", width=0)
        self.th_line = self.canvas.create_line(0, 0, 0, 26, fill="#f44", width=2)

        # Threshold
        ttk.Label(frm, text="Sensitivity (dB):").grid(row=3, column=0, sticky="w", **pad)
        self.th_var = tk.DoubleVar(value=cfg.get("threshold_db", -40.0))
        ttk.Scale(frm, from_=-70, to=-5, variable=self.th_var, length=260,
                  command=lambda v: self.on_threshold()).grid(row=3, column=1, **pad)
        self.th_label = ttk.Label(frm, width=8)
        self.th_label.grid(row=3, column=2, sticky="w", **pad)

        # Hangover
        ttk.Label(frm, text="Hold after silence (ms):").grid(row=4, column=0, sticky="w", **pad)
        self.hang_var = tk.DoubleVar(value=cfg.get("hangover_ms", 400))
        ttk.Scale(frm, from_=100, to=1500, variable=self.hang_var, length=260,
                  command=lambda v: self.on_hangover()).grid(row=4, column=1, **pad)
        self.hang_label = ttk.Label(frm, width=8)
        self.hang_label.grid(row=4, column=2, sticky="w", **pad)

        # Enabled + status
        self.en_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frm, text="Enabled", variable=self.en_var,
                        command=lambda: self.gate.set_enabled(self.en_var.get())).grid(row=5, column=0, sticky="w", **pad)
        self.status = tk.Label(frm, text="SILENT", width=14, font=("Segoe UI", 11, "bold"),
                               bg="#444", fg="white")
        self.status.grid(row=5, column=1, **pad)
        self.info = ttk.Label(frm, text="", foreground="#888")
        self.info.grid(row=6, column=0, columnspan=3, sticky="w", **pad)

        self.gate.key = self.key_var.get()
        self.on_threshold()
        self.on_hangover()
        self.restart_mic()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.tick()

    # --- handlers ---
    def selected_device(self):
        name = self.dev_var.get()
        for i, n in self.devices:
            if n == name:
                return i
        return None

    def restart_mic(self):
        try:
            name = self.mic.start(self.selected_device())
            self.info.config(text=f"Listening: {name}")
        except Exception as exc:  # noqa: BLE001
            self.info.config(text=f"Microphone error: {exc}")
        self.persist()

    def on_threshold(self):
        self.gate.threshold_db = self.th_var.get()
        self.th_label.config(text=f"{self.th_var.get():.0f} dB")
        self.persist()

    def on_hangover(self):
        self.gate.hangover_s = self.hang_var.get() / 1000.0
        self.hang_label.config(text=f"{self.hang_var.get():.0f} ms")
        self.persist()

    def bind_helper(self):
        """Click the LoL keybind field within 3s; the app then sends the key."""
        self.gate.set_enabled(False)
        key = self.key_var.get()

        def run():
            for n in (3, 2, 1):
                self.root.after(0, lambda n=n: self.bind_btn.config(text=f"Sending in {n}..."))
                time.sleep(1)
            send_key(key, up=False)
            time.sleep(0.08)
            send_key(key, up=True)
            self.root.after(0, lambda: (self.bind_btn.config(text="Send key in 3s"),
                                        self.gate.set_enabled(self.en_var.get())))

        threading.Thread(target=run, daemon=True).start()

    def persist(self):
        save_config({
            "device": self.dev_var.get(),
            "key": self.key_var.get(),
            "threshold_db": round(self.th_var.get(), 1),
            "hangover_ms": round(self.hang_var.get()),
        })

    def x_for(self, db):
        db = min(max(db, self.METER_MIN), self.METER_MAX)
        return (db - self.METER_MIN) / (self.METER_MAX - self.METER_MIN) * 420

    def tick(self):
        lvl = self.gate.level_db
        self.canvas.coords(self.bar, 0, 0, self.x_for(lvl), 26)
        tx = self.x_for(self.gate.threshold_db)
        self.canvas.coords(self.th_line, tx, 0, tx, 26)
        if self.gate.pressed:
            self.status.config(text="TALKING", bg="#2a8a3a")
        elif not self.gate.enabled:
            self.status.config(text="DISABLED", bg="#7a2a2a")
        else:
            self.status.config(text="SILENT", bg="#444")
        self.root.after(33, self.tick)

    def on_close(self):
        self.mic.stop()
        self.persist()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
