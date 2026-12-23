#!/usr/bin/env python3
"""Aesthetic Quran player for the echidna rice.

Usage:
  quran.py pick       choose reciter/surah or radio via fuzzel
  quran.py click      toggle pause, or open picker when idle
  quran.py toggle     toggle pause
  quran.py stop       stop playback
  quran.py vol up|down
  quran.py menu       open the control menu (fuzzel)
  quran.py next       next surah / next radio station
  quran.py prev       previous surah / previous radio station
  quran.py seek N     seek relative N seconds (surah playback only)
  quran.py restart    restart current surah
  quran.py mode       cycle playback mode (auto / repeat one / repeat playlist)
  quran.py waybar     output JSON for the Waybar custom module
"""

import html
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

VERSION = "1.1.0"
HOME = Path.home()
CACHE_BASE = Path(os.environ.get("XDG_CACHE_HOME") or (HOME / ".cache"))
CACHE = CACHE_BASE / "quran"
SOCK = CACHE / "mpv.sock"
STATE = CACHE / "state.json"
PIDFILE = CACHE / "mpv.pid"
SETTINGS = CACHE / "settings.json"

API_RECITERS = "https://mp3quran.net/api/v3/reciters?language=eng"
API_RADIOS = "https://mp3quran.net/api/v3/radios?language=eng"
API_SURAHS = "https://api.alquran.cloud/v1/surah"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

ICON_BOOK = ""
ICON_PAUSE = ""

ICON_FALLBACK = "audio-x-generic"


def quran_icon():
    data_home = Path(os.environ.get("XDG_DATA_HOME") or (HOME / ".local/share"))
    icon = data_home / "icons" / "quran-waybar.png"
    return str(icon) if icon.exists() else ICON_FALLBACK

MODE_ORDER = ["auto", "one", "all"]
MODE_LABELS = {
    "auto": "Auto-next",
    "one": "Repeat surah",
    "all": "Repeat playlist",
}


# ---------------------------------------------------------------- helpers
def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def load_cache(name: str, url: str, ttl: int = 7 * 24 * 3600):
    path = CACHE / name
    if path.exists() and time.time() - path.stat().st_mtime < ttl:
        try:
            return json.loads(path.read_text())
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.load(resp)
        save_json(path, data)
        return data
    except Exception:
        if path.exists():
            try:
                return json.loads(path.read_text())
            except Exception:
                pass
        raise


def get_reciters():
    return load_cache("reciters.json", API_RECITERS).get("reciters", [])


def get_radios():
    return load_cache("radios.json", API_RADIOS).get("radios", [])


def get_surahs():
    data = load_cache("surahs.json", API_SURAHS)
    items = data.get("data", data) if isinstance(data, dict) else data
    return {int(s["number"]): s for s in items}


def notify(title: str, body: str, icon: str | None = None, timeout: int = 4000):
    try:
        cmd = ["notify-send", "-a", "quran", "-t", str(timeout)]
        if icon:
            cmd += ["-i", icon]
        cmd += [title, body]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


def notify_volume(vol):
    try:
        subprocess.run(
            [
                "notify-send", "-a", "volume", "-i", "audio-volume-high",
                "-h", "string:x-canonical-private-synchronous:volume",
                "-t", "1500", "Quran Volume", f"{vol}%",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def fuzzel_choose(items, prompt, width=90, height=15):
    if not items:
        return None
    try:
        p = subprocess.run(
            [
                "fuzzel", "--dmenu", "--prompt", prompt,
                "--width", str(width), "--lines", str(height),
            ],
            input="\n".join(items).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return None
    if p.returncode != 0:
        return None
    choice = p.stdout.decode("utf-8", "replace").strip()
    return choice or None


# ---------------------------------------------------------------- mpv IPC
def ipc(command, timeout=1.2):
    if not SOCK.exists():
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(SOCK))
            s.sendall((json.dumps({"command": command}) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
            for line in buf.splitlines():
                try:
                    obj = json.loads(line.decode("utf-8", "replace"))
                except Exception:
                    continue
                if isinstance(obj, dict) and "error" in obj:
                    return obj
        return None
    except Exception:
        return None


def prop(name):
    r = ipc(["get_property", name])
    if r and r.get("error") == "success":
        return r.get("data")
    return None


def mpv_alive():
    try:
        pid = int(PIDFILE.read_text().strip())
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def clear_state():
    try:
        STATE.unlink()
    except FileNotFoundError:
        pass
    try:
        PIDFILE.unlink()
    except FileNotFoundError:
        pass


def load_state():
    if not STATE.exists():
        return None
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return None


def stop_player(quiet=True):
    if SOCK.exists():
        ipc(["quit"])
        for _ in range(12):
            time.sleep(0.05)
            if not SOCK.exists():
                break
    if PIDFILE.exists():
        try:
            pid = int(PIDFILE.read_text().strip())
            os.kill(pid, signal.SIGTERM)
            for _ in range(10):
                time.sleep(0.05)
                try:
                    os.kill(pid, 0)
                except OSError:
                    break
            else:
                os.kill(pid, signal.SIGKILL)
        except Exception:
            pass
    try:
        if SOCK.exists():
            SOCK.unlink()
    except OSError:
        pass
    clear_state()


def play_url(url, title, subtitle, kind="surah", meta=None):
    stop_player()
    CACHE.mkdir(parents=True, exist_ok=True)
    urls = list(url) if isinstance(url, (list, tuple)) else [url]
    if not urls:
        return False
    mode = get_mode()
    loop_file = "inf" if (kind == "surah" and mode == "one") else "no"
    loop_pl = "inf" if (kind == "surah" and mode == "all") else "no"
    cmd = [
        "mpv", "--no-video", "--force-window=no", "--no-terminal",
        "--really-quiet", "--audio-display=no", "--volume=70",
        "--input-ipc-server=" + str(SOCK),
        "--network-timeout=20",
        "--loop-file=" + loop_file,
        "--loop-playlist=" + loop_pl,
    ] + urls
    try:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception as e:
        notify("Quran", f"Could not start mpv:\n{e}", "dialog-error")
        return False
    PIDFILE.write_text(str(proc.pid))
    save_json(
        STATE,
        {
            "title": title,
            "subtitle": subtitle,
            "url": urls[0],
            "urls": urls,
            "kind": kind,
            "meta": meta or {},
            "started": time.time(),
        },
    )
    # wait briefly for the IPC socket
    for _ in range(25):
        time.sleep(0.1)
        if proc.poll() is not None:
            break
        if SOCK.exists() and ipc(["get_property", "pause"]) is not None:
            break
    if proc.poll() is not None:
        clear_state()
        notify("Quran", f"Playback failed:\n{subtitle}", "dialog-error")
        return False
    notify("Quran", f"{title}\n{subtitle}", None, 4000)
    return True


# ---------------------------------------------------------------- actions
def clean_moshaf_name(name: str) -> str:
    raw = name.strip()
    if raw.startswith("Rewayat "):
        raw = raw[len("Rewayat "):]
    raw = raw.replace("Hafs A'n Assem", "Hafs")
    return raw.strip()


def build_entries():
    reciters = get_reciters()
    radios = get_radios()
    entries = []
    seen_labels = set()
    for r in reciters:
        moshafs = sorted(
            r.get("moshaf", []),
            key=lambda m: int(m.get("surah_total", 0) or 0),
            reverse=True,
        )
        for m in moshafs:
            if not m.get("server") or not m.get("surah_list"):
                continue
            label = f"{r['name']} — {clean_moshaf_name(m['name'])}"
            if label in seen_labels:
                continue
            seen_labels.add(label)
            entries.append(
                {"label": label, "kind": "reciter", "reciter": r, "moshaf": m}
            )
    for rad in radios:
        if not rad.get("url"):
            continue
        entries.append(
            {
                "label": f"Radio · {rad['name']}",
                "kind": "radio",
                "radio": rad,
            }
        )
    return entries


def get_settings():
    if SETTINGS.exists():
        try:
            return json.loads(SETTINGS.read_text())
        except Exception:
            pass
    return {}


def get_mode():
    mode = get_settings().get("mode", "auto")
    return mode if mode in MODE_ORDER else "auto"


def set_mode(mode):
    s = get_settings()
    s["mode"] = mode
    save_json(SETTINGS, s)


def apply_loop_mode(st=None):
    """Apply the current loop mode to the running mpv instance."""
    if st is None:
        st, _ = refresh_status()
    if not st or st.get("kind") != "surah":
        return
    mode = get_mode()
    ipc(["set_property", "loop-file", "inf" if mode == "one" else "no"])
    ipc(["set_property", "loop-playlist", "inf" if mode == "all" else "no"])


def start_radio(rad):
    return play_url(
        rad["url"], rad["name"], "Quran Radio", kind="radio",
        meta={"radio": rad["name"], "radio_id": rad.get("id")},
    )


def start_surah(reciter, server, n, available, moshaf_name=""):
    surahs = get_surahs()
    s = surahs.get(n)
    if not s:
        return False
    server = str(server).rstrip("/")
    available = sorted(int(x) for x in available if int(x) in surahs)
    if n not in available:
        available = sorted(set(available + [n]))
    pos = available.index(n)
    tail = available[pos:]
    urls = [f"{server}/{x:03d}.mp3" for x in tail]
    title = f"{s['englishName']} — {reciter}"
    subtitle = f"Surah {n} · {s['englishNameTranslation']}"
    return play_url(
        urls, title, subtitle, kind="surah",
        meta={
            "reciter": reciter,
            "server": server,
            "moshaf": moshaf_name,
            "surah": n,
            "available": available,
            "tail": tail,
        },
    )


def pick():
    try:
        entries = build_entries()
        surahs = get_surahs()
    except Exception as e:
        notify("Quran", f"Could not load data:\n{e}", "dialog-error")
        return
    labels = [e["label"] for e in entries]
    choice = fuzzel_choose(labels, "Quran: ")
    if not choice:
        return
    try:
        entry = entries[labels.index(choice)]
    except ValueError:
        return

    if entry["kind"] == "radio":
        start_radio(entry["radio"])
        return

    reciter = entry["reciter"]
    moshaf = entry["moshaf"]
    try:
        available = [int(x) for x in str(moshaf.get("surah_list", "")).split(",") if x.strip()]
    except Exception:
        available = []
    available = sorted(n for n in available if n in surahs)
    if not available:
        notify("Quran", "No surahs found for this reciter.", "dialog-error")
        return

    surah_labels = [
        f"{n:03d} · {surahs[n]['englishName']} — {surahs[n]['englishNameTranslation']}"
        for n in available
    ]
    s_choice = fuzzel_choose(surah_labels, f"{reciter['name']}: ")
    if not s_choice:
        return
    try:
        n = int(s_choice.split(" · ", 1)[0])
    except Exception:
        return
    start_surah(
        reciter["name"], moshaf["server"], n, available,
        clean_moshaf_name(moshaf.get("name", "")),
    )


def current_surah_from_mpv(st):
    """Return the currently playing surah number from mpv's current path."""
    path = prop("path")
    if not isinstance(path, str):
        return None
    import re
    m = re.search(r"/(\d{3})\.mp3(?:$|\?)", path)
    if not m:
        return None
    return int(m.group(1))


def refresh_status():
    st = load_state()
    if not st:
        return None, False
    if not mpv_alive():
        clear_state()
        return None, False
    paused = prop("pause")
    return st, bool(paused) if paused is not None else False


def current_display(st, paused):
    """Build display title/subtitle, tracking the active playlist entry."""
    meta = st.get("meta", {})
    title = st.get("title", "Quran")
    subtitle = st.get("subtitle", "")
    if st.get("kind") == "surah":
        n = current_surah_from_mpv(st)
        if n:
            try:
                surahs = get_surahs()
                s = surahs.get(n)
                if s:
                    title = f"{s['englishName']} — {meta.get('reciter', '')}".strip(" —")
                    subtitle = f"Surah {n} · {s['englishNameTranslation']}"
            except Exception:
                pass
    return title, subtitle


def click():
    st, paused = refresh_status()
    if not st:
        pick()
        return
    ipc(["cycle", "pause"])


def toggle():
    st, _ = refresh_status()
    if st:
        ipc(["cycle", "pause"])


def change_volume(delta):
    vol = prop("volume")
    if vol is None:
        return
    ipc(["add", "volume", delta])
    new_vol = prop("volume")
    if new_vol is None:
        new_vol = vol + delta
    notify_volume(int(round(new_vol)))


def step_radio(st, direction):
    radios = [r for r in get_radios() if r.get("url")]
    if not radios:
        return False
    meta = st.get("meta", {})
    rid = meta.get("radio_id")
    name = meta.get("radio")
    idx = None
    if rid is not None:
        for i, r in enumerate(radios):
            if r.get("id") == rid:
                idx = i
                break
    if idx is None:
        for i, r in enumerate(radios):
            if r.get("name") == name:
                idx = i
                break
    if idx is None:
        idx = 0
    return start_radio(radios[(idx + direction) % len(radios)])


def next_track():
    st, _ = refresh_status()
    if not st:
        pick()
        return
    if st.get("kind") == "radio":
        step_radio(st, 1)
    else:
        ipc(["playlist_next", "force"])


def prev_track():
    st, _ = refresh_status()
    if not st:
        pick()
        return
    if st.get("kind") == "radio":
        step_radio(st, -1)
        return
    pos = prop("playlist-playing-pos")
    if isinstance(pos, int) and pos <= 0:
        ipc(["seek", 0, "absolute"])
    else:
        ipc(["playlist_prev", "force"])


def seek_relative(seconds):
    st, _ = refresh_status()
    if not st or st.get("kind") != "surah":
        return
    ipc(["seek", int(seconds), "relative"])


def restart_surah():
    st, _ = refresh_status()
    if not st or st.get("kind") != "surah":
        return
    ipc(["seek", 0, "absolute"])


def cycle_mode():
    mode = get_mode()
    new = MODE_ORDER[(MODE_ORDER.index(mode) + 1) % len(MODE_ORDER)]
    set_mode(new)
    apply_loop_mode()
    notify("Quran", f"Playback mode:\n{MODE_LABELS[new]}", None, 2500)


def control_menu():
    st, paused = refresh_status()
    if not st:
        pick()
        return

    options = []
    options.append(("toggle", "Resume" if paused else "Pause"))
    if st.get("kind") == "radio":
        options.append(("next", "Next station"))
        options.append(("prev", "Previous station"))
    else:
        options.append(("next", "Next surah"))
        options.append(("prev", "Previous surah"))
        options.append(("restart", "Restart surah"))
        options.append(("back15", "Back 15 seconds"))
        options.append(("fwd15", "Forward 15 seconds"))
        options.append(("mode", f"Mode: {MODE_LABELS[get_mode()]} (cycle)"))
    options.append(("pick", "New selection"))
    options.append(("stop", "Stop"))

    labels = [label for _, label in options]
    choice = fuzzel_choose(labels, "Quran: ", width=40, height=len(labels))
    if not choice:
        return
    action = next((key for key, label in options if label == choice), None)
    if action == "toggle":
        toggle()
    elif action == "next":
        next_track()
    elif action == "prev":
        prev_track()
    elif action == "restart":
        restart_surah()
    elif action == "back15":
        seek_relative(-15)
    elif action == "fwd15":
        seek_relative(15)
    elif action == "mode":
        cycle_mode()
    elif action == "pick":
        pick()
    elif action == "stop":
        stop_player()


def waybar_output():
    st, paused = refresh_status()
    if not st:
        return {
            "text": "Quran",
            "tooltip": (
                "Quran Player\n"
                "Left click: choose reciter/surah/radio\n"
                "Right click: control menu"
            ),
            "class": "stopped",
            "alt": "stopped",
        }
    title_raw, subtitle_raw = current_display(st, paused)
    title = html.escape(title_raw)
    subtitle = html.escape(subtitle_raw)
    state_word = "Paused" if paused else "Playing"
    is_surah = st.get("kind") == "surah"
    mode_line = f" · {MODE_LABELS[get_mode()]}" if is_surah else ""
    next_word = "next surah" if is_surah else "next station"
    tooltip = (
        f"{title}\n{subtitle}\n{state_word}{mode_line}\n\n"
        "Left click: Play/Pause\n"
        "Right click: control menu (next, prev, ±15s, loop, stop)\n"
        f"Middle click: {next_word}\n"
        "Scroll: volume\n"
        "SUPER+SHIFT+Q: new selection"
    )
    return {
        "text": title,
        "tooltip": tooltip,
        "class": "paused" if paused else "playing",
        "alt": "paused" if paused else "playing",
    }


# ---------------------------------------------------------------- main
def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "waybar"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
    elif cmd in ("-V", "--version", "version"):
        print(f"quran-waybar {VERSION}")
    elif cmd == "waybar":
        print(json.dumps(waybar_output(), ensure_ascii=False))
    elif cmd == "pick":
        pick()
    elif cmd in ("click", "toggle"):
        click()
    elif cmd == "menu":
        control_menu()
    elif cmd == "next":
        next_track()
    elif cmd == "prev":
        prev_track()
    elif cmd == "seek":
        try:
            seek_relative(int(sys.argv[2]))
        except Exception:
            pass
    elif cmd == "restart":
        restart_surah()
    elif cmd == "mode":
        cycle_mode()
    elif cmd == "stop":
        stop_player()
    elif cmd == "vol":
        direction = sys.argv[2] if len(sys.argv) > 2 else "up"
        change_volume(5 if direction == "up" else -5)
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
