@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
start "" pythonw voice_activator.py
