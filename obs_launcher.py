"""OBS-Skript: startet server.py unsichtbar mit OBS und beendet es wieder, wenn OBS schliesst.
OBS: Werkzeuge -> Skripte -> "+" -> diese Datei waehlen.
(Einmalig: Werkzeuge -> Skripte -> Python-Einstellungen -> Pfad zur Python-Installation setzen.)
"""
import os
import shutil
import subprocess
import sys

import obspython as obs

HERE = os.path.dirname(os.path.abspath(__file__))
proc = None
python_path = ""
steam_path = ""  # leer = Steam automatisch finden


def script_description():
    return ("Startet das Steam-Download-Overlay (server.py) automatisch im Hintergrund.\n"
            "Normalerweise musst du hier nichts einstellen. Browserquelle: http://localhost:8765/")


def script_defaults(settings):
    own = os.path.join(sys.base_prefix, "pythonw.exe")  # das Python, das OBS selbst geladen hat
    default = own if os.path.exists(own) else (shutil.which("pythonw") or "pythonw")
    obs.obs_data_set_default_string(settings, "python", default)
    obs.obs_data_set_default_string(settings, "steam", "")


def script_properties():
    p = obs.obs_properties_create()
    obs.obs_properties_add_path(p, "python", "pythonw.exe (automatisch)", obs.OBS_PATH_FILE, "Programm (*.exe)", None)
    obs.obs_properties_add_path(p, "steam", "Steam-Ordner (leer = automatisch)", obs.OBS_PATH_DIRECTORY, "", None)
    return p


def script_update(settings):
    global python_path, steam_path
    python_path = obs.obs_data_get_string(settings, "python")
    steam_path = obs.obs_data_get_string(settings, "steam")
    stop()
    start()


def start():
    global proc
    if proc and proc.poll() is None:
        return
    exe = python_path
    # Der Microsoft-Store-Platzhalter (WindowsApps\python.exe) startet nichts -> stattdessen das Python nehmen, das OBS geladen hat
    own = os.path.join(sys.base_prefix, "pythonw.exe")
    if (not exe or "windowsapps" in exe.lower()) and os.path.exists(own):
        exe = own
    # pythonw statt python: kein Konsolenfenster
    if exe.lower().endswith("python.exe"):
        alt = exe[:-10] + "pythonw.exe"
        if os.path.exists(alt):
            exe = alt
    try:
        log = open(os.path.join(HERE, "server.log"), "w", encoding="utf-8")
        proc = subprocess.Popen(
            [exe, os.path.join(HERE, "server.py")] + (["--steam", steam_path] if steam_path.strip() else []),
            cwd=HERE, creationflags=0x08000000,  # CREATE_NO_WINDOW
            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
        )
        obs.script_log(obs.LOG_INFO, f"Overlay-Server gestartet: {exe} (Log: server.log)")
    except OSError as e:
        obs.script_log(obs.LOG_WARNING, f"Overlay-Server konnte nicht starten: {e}")


def stop():
    global proc
    if proc and proc.poll() is None:
        proc.terminate()
    proc = None


def script_load(settings):
    pass


def script_unload():
    stop()
