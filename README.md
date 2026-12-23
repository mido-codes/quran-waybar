# quran-waybar

An aesthetic Quran recitation & radio player for Wayland tiling setups.
Pick a reciter and surah (or a live Quran radio) from a fuzzel overlay, play it
with `mpv`, and optionally control it from a compact Waybar pill — styled for
the dark sage-green *echidna* rice.

No local music library needed: audio is streamed from [mp3quran.net](https://mp3quran.net).

![Waybar pill preview](assets/preview.png)

## Features

- **300+ reciter / riwaya entries** and **178 live Quran radios** from the mp3quran.net API
- **Fuzzel overlay picker** with fuzzy search for reciter, surah and radio
- **mpv background playback** controlled over its IPC socket (pause/resume, stop, volume)
- **Playlist / auto-next**: after choosing a surah, the remaining surahs of that reciter are queued in mpv and play automatically
- **Playback modes**: Auto-next (stops after the last queued surah), Repeat surah, Repeat playlist
- **Full controls**: next/previous surah, seek ±15 s, restart surah, next/previous radio station
- **Control menu** in Fuzzel, no terminal needed
- **Optional Waybar pill** showing the current recitation:
  - left click — play/pause (opens picker when idle)
  - right click — control menu (next/prev, ±15 s, mode, stop, new selection)
  - middle click — next surah / next radio station
  - scroll — volume ±5 %
- **Dunst / notify-send** notifications on start, mode changes and volume changes — text-only, without custom notification icons
- **Pure Python standard library** — no pip packages
- API responses cached for 7 days in `${XDG_CACHE_HOME:-~/.cache}/quran`

## Requirements

- Linux with Wayland (tested on CachyOS + MangoWM + Waybar + foot)
- `python3`, `mpv`, `notify-send` (`libnotify`)
- `fuzzel` for the picker
- `waybar` (optional — everything works without the pill)

Arch / CachyOS:

```bash
sudo pacman -S python mpv fuzzel libnotify waybar
```

## Installation

```bash
git clone https://github.com/mido-codes/quran-waybar.git
cd quran-waybar
./install.sh
```

The installer copies `quran.py` to `~/.local/bin/quran.py`, installs the
crescent app icon to `~/.local/share/icons/quran-waybar.png`, and installs the
desktop entry `~/.local/share/applications/quran-player.desktop` (so **Quran**
also appears in fuzzel/rofi with the icon). No root is required.

## Usage

```bash
quran.py pick        # fuzzel overlay: reciter/surah or radio
quran.py menu        # fuzzel control menu
quran.py toggle      # pause / resume
quran.py stop        # stop playback
quran.py next        # next surah / next radio station
quran.py prev        # previous surah / previous radio station
quran.py seek N      # seek relative N seconds (e.g. -15, 15)
quran.py restart     # restart current surah
quran.py mode        # cycle playback mode
quran.py vol up      # volume +5 %
quran.py vol down    # volume -5 %
quran.py waybar      # JSON output for the Waybar custom module
```

In the picker, choose a reciter (name + riwaya/moshaf), then a surah
(`001 · Al-Faatiha` … `114 · An-Naas`). Entries prefixed with `Radio ·` are
live streams. Type to filter, arrows to move, `Enter` to select, `Esc` to cancel.

After picking a surah, all following surahs of that reciter are queued and play
automatically when the current one finishes. The loop mode cycles between:

1. **Auto-next** — play through the queue and stop at the end
2. **Repeat surah** — repeat the current surah
3. **Repeat playlist** — repeat the whole queue from the selected surah

For radios, `next`/`prev` zap to the next/previous station; seeking does not
apply to live streams.

### Keybinding (MangoWM)

```conf
bind=SUPER+SHIFT,Q,spawn_shell,~/.local/bin/quran.py pick
```

Reload MangoWM after editing:

```bash
mmsg dispatch reload_config
```

Any other compositor works too — bind a key to `quran.py pick`.

### Waybar pill (optional)

1. Add `"custom/quran"` to `"modules-right"` in `~/.config/waybar/config.jsonc`.
2. Add the module block from [`contrib/waybar/config.jsonc`](contrib/waybar/config.jsonc).
3. Append [`contrib/waybar/style.css`](contrib/waybar/style.css) to your Waybar stylesheet.
4. Reload: `pkill -USR2 -x waybar`.

The pill shows `Quran` when idle, `Surah — Reciter` while playing, and a pause
icon while paused (icons are mapped via `format-icons` in the module config).
Tooltips show the surah translation, active playback mode and controls.
Right-click opens the Fuzzel control menu (play/pause, next/previous surah,
restart, ±15 s, playback mode, new selection, stop).

The CSS uses the echidna palette (`#212020`, `#252525`, `#f2f2f2`, `#c3d9ac`);
change it in `style.css` to match your own theme.

## How it works

- **Reciters, moshaf and radios**: [mp3quran.net API v3](https://mp3quran.net/api/v3/)
  (`reciters`, `radios`). Surah audio is streamed from each moshaf's CDN server.
- **Surah names/translations**: [alquran.cloud API](https://alquran.cloud/api).
- **Playback**: `mpv --no-video` with `--input-ipc-server` for control. The
  following surahs are passed as an mpv playlist, so auto-next and looping are
  handled natively by mpv; skip/previous/seek use mpv IPC commands.
- **State/cache**: `~/.cache/quran/` (override with `XDG_CACHE_HOME`).

## Notes

- Audio only — no Quran text is displayed; an internet connection is required.
- Tested with Waybar 0.16, fuzzel 1.15, mpv 0.42 on MangoWM; other Wayland
  compositors with layer-shell Waybar should work as well.
- Notifications are intentionally icon-less so Dunst doesn't show the default
  green music-note icon.
- Not affiliated with mp3quran.net or alquran.cloud. All recitations belong to
  their respective reciters/publishers.

## License

[MIT](LICENSE) © 2026 Dogukan Karademir (mido-codes)
