# 🎙️ Voz Livre

> Voice activation for League of Legends voice chat. Talk and your mic opens; stop talking and it closes. No more holding a key in the middle of a teamfight.

LoL voice chat only works with **push-to-talk**: you have to hold a key every time you want to speak. That gets in the way of your mechanics, you forget to press it, and your calls come out half-cut.

**Voz Livre** ("free voice" in Portuguese) listens to your microphone and **holds your push-to-talk key for you** whenever it detects your voice. When you stop talking, it releases the key after a short delay so the end of your sentence isn't cut off.

```
   you talk   ──►  mic picks up voice ──►  app holds    [Delete]  ──►  LoL transmits
   silence    ──►  waits ~400 ms      ──►  app releases [Delete]  ──►  mic closes
```

---

## ✨ Features

- 🎚️ **Real-time level meter** with a line showing the activation threshold. You can see at a glance where your background noise ends and your voice begins.
- ⏱️ **Adjustable release time** (100–1500 ms): the mic stays open for a moment after you stop talking, so words don't get chopped.
- 🛡️ **Click filter**: clicks and short noises don't trigger the mic.
- ⌨️ **Keys you don't use in game**: Delete, Insert, Home, End, Page Up/Down, numpad, Scroll Lock, F13–F24.
- 🎯 **Bind helper**: the *"Send key in 3s"* button presses the key for you, so you can bind even keys your keyboard doesn't have (F13–F24).
- 🎤 **Microphone selection**.
- 💾 **Settings saved automatically** to a `config.json` next to the program.
- 🪶 **Lightweight**: a single `.exe`, no installation. Only one dependency (`sounddevice`).

---

## 📥 Download and usage

### Option 1: Executable (recommended)

1. Download `VozLivre.exe` from the [**Releases**](../../releases) page.
2. Run it.
   - Windows may show a **SmartScreen** warning because the executable isn't signed. Click **More info → Run anyway**.
3. Done. Now follow [Setting it up in LoL](#-setting-it-up-in-lol).

### Option 2: Run from source

Requires **Windows** and **Python 3.10+**.

```bat
git clone https://github.com/davi-canuto/voz-livre.git
cd voz-livre
pip install -r requirements.txt
python voice_activator.py
```

You can also double-click `start.bat`, which installs the dependencies and opens the app.

---

## 🎮 Setting it up in LoL

1. In the app, pick a **key you don't use in game** (default: `Delete`).
2. In LoL, open **Settings → Hotkeys** and find the voice chat **push-to-talk** option.
3. Click the key field and press the same key you chose in the app.
   - If you chose a key your keyboard doesn't have (e.g. `F13`), click **"Send key in 3s"** in the app and switch back to the LoL key field within 3 seconds.
4. **Calibrate the sensitivity:**
   - Stay silent and watch how far the bar goes: that's your background noise.
   - Talk normally and watch how far it goes.
   - Put the **red line between the two**.
5. Talk and check that the indicator switches to **TALKING** and that the voice icon lights up in game. ✅

### Recommended settings

| Setting | Suggested value | Notes |
|---|---|---|
| Sensitivity | between -45 and -30 dB | depends heavily on your mic and room |
| Hold after silence | 300 to 500 ms | lower values may chop your sentences |

---

## ❓ Troubleshooting

<details>
<summary><b>The app shows "TALKING" but LoL doesn't transmit</b></summary>

- Make sure the key bound in LoL is **the same** one selected in the app.
- If LoL (or the Riot Client) runs **as administrator**, the app must run as administrator too. Windows blocks simulated keys sent from a normal program to an elevated one. Right-click the `.exe` and choose **Run as administrator**.
- Try another key (e.g. `Insert` or `Numpad +`).
</details>

<details>
<summary><b>The mic triggers on keyboard or fan noise</b></summary>

- Drag **sensitivity** to the right (less sensitive).
- Use a noise filter on your mic, such as NVIDIA Broadcast, Krisp or your headset driver's noise suppression. Select the filter's **virtual mic** in the app so it reads the already-filtered audio.
</details>

<details>
<summary><b>The beginning or end of my words is cut off</b></summary>

- End cut off: increase **"Hold after silence"**.
- Beginning cut off: make the app a bit more sensitive (red line further left).
</details>

<details>
<summary><b>Windows Defender or my antivirus flagged the .exe</b></summary>

Executables built with PyInstaller sometimes trigger false positives. The code is open, so you can read `voice_activator.py` (it's a single file) and run it directly with Python, or build your own `.exe` (see below).
</details>

---

## 🔨 Building the executable

```bat
pip install -r requirements.txt pyinstaller
build.bat
```

The executable ends up in `dist\VozLivre.exe`.

---

## ⚙️ How it works

Everything fits in a single file, [`voice_activator.py`](voice_activator.py):

1. **Capture**: `sounddevice` reads the microphone in **10 ms** blocks.
2. **Detection**: computes each block's level (RMS in dBFS). If **2 consecutive blocks** exceed the threshold, it counts as voice. This ignores clicks and pops.
3. **Key press**: sends a *key down* through the Windows `SendInput` API using **scancodes**, which is what games read. The key stays held while there is voice.
4. **Release**: after X ms without voice, it sends the *key up*.

The app **does not read or modify game memory**, doesn't inject anything into the LoL process and doesn't automate any gameplay action. It does exactly what your finger would do: hold the voice key.

---

## ⚠️ Disclaimer

This project is **not affiliated with, endorsed or sponsored by Riot Games**. League of Legends and Riot Games are trademarks of Riot Games, Inc.

The app only simulates a key press, but Riot has not officially approved any third-party tool. **Use at your own risk.**

---

## 🤝 Contributing

Issues and pull requests are welcome! Some ideas:

- [ ] Global hotkey to toggle the app on and off
- [ ] System tray icon (minimize to tray)
- [ ] Smarter voice detection (VAD) instead of just volume
- [ ] UI translations (e.g. Portuguese)

---

## 📄 License

[MIT](LICENSE). Do whatever you want, just keep the credits.
