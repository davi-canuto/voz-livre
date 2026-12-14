@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onefile --windowed --name VozLivre voice_activator.py
