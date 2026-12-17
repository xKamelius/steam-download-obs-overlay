"""Steam-Download-Overlay: liest Steams appmanifest_*.acf, misst das Netzwerk live und liefert JSON + Overlay.
Start: python server.py [--steam "<Steam-Ordner>"] [--port 8765]   (ohne --steam wird Steam automatisch gefunden)
OBS:   Browserquelle -> http://localhost:8765/   (Breite 800, Hoehe 330)

Prozent = "Patching files": live aus den Schreibzugriffen von steam.exe, Gesamtmenge aus content_log.txt (stage 0/S).
Netzwerk = Live-Messung (netstat), Festplatte = Schreibrate von steam.exe. Rohdaten: samples.log
"""
import argparse, collections, ctypes, glob, json, os, re, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
KV = re.compile(r'"([^"]+)"\s+"([^"]*)"')
LOCK = threading.Lock()
STATE = {"active": False}


def library_dirs(steam):
    dirs = [os.path.join(steam, "steamapps")]
    try:
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="ignore") as f:
            for k, v in KV.findall(f.read()):
                if k == "path":
                    dirs.append(os.path.join(v.replace("\\\\", "\\"), "steamapps"))
    except OSError:
        pass
    return list(dict.fromkeys(dirs))


def read_acf(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        return dict(KV.findall(f.read()))


def net_rx():
    """Gesamt empfangene Bytes aller Adapter (netstat -e), live und ohne Zusatzpakete."""
    try:
        out = subprocess.run(["netstat", "-e"], capture_output=True, text=True, errors="replace",
                             timeout=3, creationflags=0x08000000, stdin=subprocess.DEVNULL).stdout
    except Exception:
        return None
    for line in out.splitlines():
        p = line.split()
        if len(p) == 3 and p[1].isdigit() and p[2].isdigit():
            return int(p[1])
    return None


def find_candidate(steam, watch=None):
    """Spiel, das Steam gerade herunterlaedt/patcht. Gemessen: laufend = StateFlags 1030, pausiert = 1038.
    Pausierte Spiele zeigen wir nur, wenn wir sie vorher selbst laufen sahen (watch). Aus der Warteschlange
    entfernte oder lange pausierte Eintraege (Flag 512) bleiben im Manifest haengen und werden ignoriert."""
    best = None
    for lib in library_dirs(steam):
        for p in glob.glob(os.path.join(lib, "appmanifest_*.acf")):
            try:
                d = read_acf(p)
                flags = int(d.get("StateFlags", 0))
                if not flags & 1024:  # 1024 = Update gestartet (256 gibt es schon beim Vorbereiten/Preallocating)
                    continue
                appid = d["appid"]
                mtime = os.path.getmtime(p)
                running = bool(flags & 256) or not flags & (8 | 512)
                if not running and (flags & 512 or appid != watch or time.time() - mtime > 1800):
                    continue  # nur kuerzlich pausierte Downloads zeigen, die wir laufen sahen
                key = (running, os.path.isdir(os.path.join(lib, "downloading", appid)), mtime)
                c = {"appid": appid, "name": d.get("name", "Unbekannt"), "paused": not running, "flags": flags,
                     "done": int(d.get("BytesDownloaded", 0)), "total": int(d.get("BytesToDownload", 0)),
                     "sdone": int(d.get("BytesStaged", 0)), "stotal": int(d.get("BytesToStage", 0))}
            except (OSError, ValueError, KeyError):
                continue
            if not best or key > best[0]:
                best = (key, c)
    return best[1] if best else None


def app_state(steam, appid):
    """(StateFlags, Name, BytesToDownload) aus dem Manifest eines Spiels, in irgendeiner Bibliothek."""
    for lib in library_dirs(steam):
        p = os.path.join(lib, f"appmanifest_{appid}.acf")
        if os.path.exists(p):
            try:
                d = read_acf(p)
                return int(d.get("StateFlags", 0)), d.get("name", "Unbekannt"), int(d.get("BytesToDownload", 0))
            except (OSError, ValueError):
                pass
    return None


class _IOC(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("rop", "wop", "oop", "rb", "wb", "ob")]


_steam_h = None
_steam_h_try = 0.0


def steam_writes():
    """Bisher von steam.exe auf die Festplatte geschriebene Bytes (live). Das ist Steams 'Disk usage' / 'Patching files'."""
    global _steam_h, _steam_h_try
    k = ctypes.windll.kernel32
    if _steam_h is None and time.time() - _steam_h_try > 5:
        _steam_h_try = time.time()
        try:
            out = subprocess.run(["tasklist", "/fi", "imagename eq steam.exe", "/fo", "csv", "/nh"], capture_output=True,
                                 text=True, errors="replace", timeout=5, creationflags=0x08000000,
                                 stdin=subprocess.DEVNULL).stdout
            pid = int(out.split(",")[1].strip('"'))
            k.OpenProcess.restype = ctypes.c_void_p
            _steam_h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        except Exception:
            _steam_h = None
    if not _steam_h:
        _steam_h = None
        return None
    io = _IOC()
    if not k.GetProcessIoCounters(ctypes.c_void_p(_steam_h), ctypes.byref(io)):
        k.CloseHandle(ctypes.c_void_p(_steam_h))
        _steam_h = None
        return None
    return io.wb


UPD = re.compile(r"update started : download \d+/(\d+), store \d+/(\d+), reuse \d+/(\d+), delta \d+/(\d+), stage \d+/(\d+)")


def log_totals(steam, appid):
    """(Download-Bytes, Stage-Bytes) dieses Updates aus content_log.txt ('update started : ... stage 0/S')."""
    try:
        with open(os.path.join(steam, "logs", "content_log.txt"), "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 400000))
            text = f.read().decode("utf-8", errors="ignore")
    except OSError:
        return 0, 0
    i = text.rfind(f"AppID {appid} update started")
    m = UPD.search(text, i) if i >= 0 else None
    return (int(m.group(1)), int(m.group(5))) if m else (0, 0)


def log_phase(steam, appid):
    """Aktuelle Steam-Phase aus content_log.txt, z.B. 'Running Update,Staging,' / 'Verifying Staged' / 'Committing'."""
    try:
        path = os.path.join(steam, "logs", "content_log.txt")
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 200000))
            text = f.read().decode("utf-8", errors="ignore")
    except OSError:
        return ""
    key = f"AppID {appid} App update changed : "
    i = text.rfind(key)
    return text[i + len(key): text.find("\n", i)].strip() if i >= 0 else ""


def sampler(steam):
    global STATE
    dbg = open(os.path.join(HERE, "samples.log"), "a", encoding="utf-8", buffering=1)  # Rohdaten zum Abgleichen mit Steam
    net_hist = collections.deque(maxlen=120)
    disk_hist = collections.deque(maxlen=120)
    prev_rx = prev_t = prev_w = None
    disk_speed = 0.0
    speed, cur, last_seen, finish_until = 0.0, None, 0.0, 0.0
    pending, celeb = {}, None
    while True:
        rx, now = net_rx(), time.time()
        if rx is not None and prev_rx is not None and now > prev_t:
            speed = 0.6 * max(0.0, (rx - prev_rx) / (now - prev_t)) + 0.4 * speed
        w = steam_writes()
        if w is not None and prev_w is not None and now > prev_t:
            disk_speed = 0.6 * max(0.0, (w - prev_w) / (now - prev_t)) + 0.4 * disk_speed
        prev_rx, prev_t, prev_w = rx, now, w

        c = find_candidate(steam, cur["appid"] if cur else None)
        if c:
            last_seen = now
            finish_until = 0.0
            if c["paused"]:
                speed = 0.0  # Steam laeuft nicht -> anderer Netzwerkverkehr zaehlt nicht
            if not cur or cur["appid"] != c["appid"]:
                if cur:  # Anzeige wechselt zum naechsten Spiel: das vorige merken, evtl. war es gerade fertig -> Konfetti
                    pending[cur["appid"]] = {"name": cur["name"], "total": cur["total"], "t": now}
                ltot = log_totals(steam, c["appid"])
                cur = {"appid": c["appid"], "acf": c["done"], "base": rx, "shown": c["done"],
                       "sacf": c["sdone"], "wbase": w, "sshown": c["sdone"], "ltot": ltot,
                       "name": c["name"], "total": c["total"]}
                net_hist.clear()
                disk_hist.clear()
            else:
                if c["done"] != cur["acf"]:
                    cur["acf"], cur["base"] = c["done"], rx
                if c["sdone"] != cur["sacf"]:  # Steam hat den Wert (z.B. beim Pausieren) neu geschrieben -> neu verankern
                    cur["sacf"], cur["wbase"] = c["sdone"], w
                if not cur["ltot"][1]:
                    cur["ltot"] = log_totals(steam, c["appid"])

            # Download-Bytes: Steam schreibt ruckweise -> zwischen den Updates mit dem Netzwerkverkehr hochrechnen
            delta = rx - cur["base"] if (rx is not None and cur["base"] is not None and not c["paused"]) else 0
            est = max(cur["shown"], cur["acf"] + delta)
            total = c["total"] or cur["ltot"][0]
            if total:
                est = min(est, total * 0.999 if cur["acf"] < total else total)
            cur["shown"] = est

            # Patching-Fortschritt ("Patching files"): Steams Datei wird nur beim Pausieren aktualisiert -> live aus den
            # Schreibzugriffen von steam.exe berechnen, verankert am zuletzt gespeicherten Wert
            stotal = c["stotal"] or cur["ltot"][1]
            written = (w - cur["wbase"]) if (w is not None and cur["wbase"] is not None) else 0
            sest = max(cur["sshown"], cur["sacf"] + max(0, written))
            if stotal:
                sest = min(sest, stotal)
            cur["sshown"] = sest
            disk = 0.0 if c["paused"] else disk_speed

            if stotal:
                percent = sest / stotal * 100
            else:
                percent = est / total * 100 if total else 0
            # Solange Steam das Spiel nicht als fertig meldet (Verifizieren/Installieren laeuft noch), nie 100 % anzeigen
            percent = min(percent, 99.9)
            phase_log = log_phase(steam, c["appid"])
            dbg.write(f"{time.strftime('%H:%M:%S')} {c['appid']} fl={c['flags']} dl={c['done']}/{c['total']} "
                      f"stage={c['sdone']}/{c['stotal']}(log {cur['ltot'][1]}) sest={sest/1e6:.0f}MB "
                      f"net={speed/1e6:.1f}MB/s disk={disk_speed/1e6:.1f}MB/s "
                      f"shown={percent:.1f}% phase={phase_log}\n")
            dl_done = bool(total) and est >= total * 0.995
            etas = []
            if total and not dl_done and speed > 50000:
                etas.append((total - est) / speed)
            if stotal and disk > 50000:
                etas.append((stotal - sest) / disk)
            net_hist.append(speed)
            disk_hist.append(disk)
            new = {"active": True, "appid": c["appid"], "name": c["name"], "paused": c["paused"],
                   "done": est, "total": total, "percent": min(percent, 100.0),
                   "phase": "patching" if dl_done else "downloading",
                   "speed": speed, "disk": disk, "eta": max(etas) if etas else None,
                   "history": list(net_hist), "disk_history": list(disk_hist)}
            with LOCK:
                STATE = new
        elif cur:
            st = app_state(steam, cur["appid"])
            flags = st[0] if st else 0
            if flags & 4 and not flags & (2 | 256 | 1024):
                # Steam hat das Spiel als "fertig installiert" markiert -> Abschluss feiern
                celeb = {"appid": cur["appid"], "name": cur["name"], "total": st[2] or cur["total"], "at": now,
                         "until": now + 20}
                with LOCK:
                    STATE = dict(STATE, active=True, finished=True, finished_at=now, paused=False,
                                 percent=100.0, done=st[2] or STATE.get("total", 0), total=st[2] or STATE.get("total", 0),
                                 speed=0.0, disk=0.0, eta=None)
                finish_until = now + 20
                cur = None
                net_hist.clear()
                disk_hist.clear()
            elif flags & (256 | 1024) and not flags & (8 | 512):
                last_seen = now
            elif now - last_seen > 4:
                cur = None
                net_hist.clear()
                disk_hist.clear()
                with LOCK:
                    STATE = {"active": False}
        if finish_until and not cur and now > finish_until:
            finish_until = 0.0
            with LOCK:
                STATE = {"active": False}

        # Zuvor angezeigte Spiele pruefen, die inzwischen von der Anzeige abgeloest wurden: fertig installiert -> feiern,
        # auch wenn schon das naechste Spiel in der Warteschlange laeuft
        for appid, info in list(pending.items()):
            st = app_state(steam, appid)
            flags = st[0] if st else 0
            if flags & 4 and not flags & (2 | 256 | 1024):
                celeb = {"appid": appid, "name": info["name"], "total": st[2] or info["total"], "at": now, "until": now + 20}
                del pending[appid]
            elif now - info["t"] > 180:
                del pending[appid]  # nie fertig geworden (entfernt/pausiert) -> keine Feier

        with LOCK:  # Feier-Daten an den aktuellen Status haengen, solange sie laufen (unabhaengig vom angezeigten Download)
            if celeb and now < celeb["until"]:
                STATE = dict(STATE, celebrate=celeb)
            else:
                celeb = None
                if "celebrate" in STATE:
                    STATE = {k: v for k, v in STATE.items() if k != "celebrate"}
        time.sleep(max(0.0, 1.0 - (time.time() - now)))


def find_steam():
    """Steam-Ordner automatisch finden: erst Windows-Registry, dann uebliche Orte."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0])
            if os.path.isdir(os.path.join(p, "steamapps")):
                return p
    except Exception:
        pass
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam", r"D:\Steam", r"D:\Program Files (x86)\Steam",
              r"E:\Steam", r"F:\Steam", r"F:\Program Files (x86)\Steam"):
        if os.path.isdir(os.path.join(p, "steamapps")):
            return p
    return r"C:\Program Files (x86)\Steam"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steam", default="", help="Steam-Ordner (leer = automatisch finden)")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    a.steam = a.steam or find_steam()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *args): pass

        def do_GET(self):
            if self.path.startswith("/api/status"):
                with LOCK:
                    body, ctype = json.dumps(STATE).encode(), "application/json"
            else:
                with open(os.path.join(HERE, "overlay.html"), "rb") as f:
                    body, ctype = f.read(), "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    threading.Thread(target=sampler, args=(a.steam,), daemon=True).start()
    print(f"Overlay: http://localhost:{a.port}/   (Steam: {a.steam})")
    print(f"Dateien aus: {HERE}")

    class Srv(ThreadingHTTPServer):
        allow_reuse_address = False  # unter Windows sonst: zwei Server teilen sich denselben Port

    try:
        srv = Srv(("127.0.0.1", a.port), H)
    except OSError:
        raise SystemExit(f"Port {a.port} ist belegt - laeuft noch ein alter Server?")
    srv.serve_forever()


if __name__ == "__main__":
    main()
