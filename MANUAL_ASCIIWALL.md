# AsciiWall user manual

## Installation and launch

Keep the project in a permanent directory. Run `bash install.sh` as a normal user. The installer uses sudo only for system packages. Use `bash install.sh --dry-run` to inspect the selected command. Fedora and Arch package lists are inherited from the previous scripts; APT, Zypper and XBPS branches are experimental and have not been tested on those distributions.

Dependencies: Python 3, GTK 3, PyGObject, Cairo/Pycairo, NumPy, Pango, GTK Layer Shell for compatible Wayland compositors, and OpenGL 3.3 or GLES 3.0 for GPU rendering.

```bash
python3 asciiwall.py --doctor
python3 asciiwall-gui.py
python3 asciiwall.py --list
python3 asciiwall.py --help
```

## Effects and appearance

GPU effects: fluid, drift, halo, caustics, contour, ripple, mesh, interference, constellation, cascade, capillary, aurora, topographic, ribbon, field, sandstorm.

CPU effects: contour, rain, wave, stars, image. Contour defaults to CPU in automatic mode. Select `--renderer gl` for GPU contour. Field uses a word as its background; extended mode is not supported for Field or CPU effects.

```bash
python3 asciiwall.py --renderer gl --effect ribbon --palette ocean --pointer events
python3 asciiwall.py --effect field --word LINUX
python3 asciiwall.py --renderer cpu --effect image --image ~/Pictures/photo.jpg --color-mode full --shimmer 0
```

Palettes: amber, crimson, ember, forest, graphite, lavender, mint, mono, ocean, paper, rose, violet. Use `--list` for character presets. Use `--font`, `--font-size`, `--charset`, `--color`, `--accent`, `--bg`, `--density`, `--opacity`, `--speed`, `--glow` and `--scale` to customize appearance. Image mode supports `--invert` and original colors via `--color-mode full`. `--bpm` provides manual beat timing, not automatic audio analysis.

## Control Center

The Control Center uses native sidebar navigation with seven sections: Appearance, Colors, Interaction, Settings, Gaming Mode, Performance and Updates. Advanced controls are expandable; Reload and Restore defaults are in advanced engine settings. Choose a preset, then Apply and save. Options marked with an asterisk require Start / restart. Closing the GUI does not stop the wallpaper. Restore defaults requests confirmation. The preview is illustrative, not an exact shader rendering. Installed monospace fonts are detected; custom font names are accepted. Missing recommended fonts are marked Not installed. Run `bash install.sh --fonts-only --dry-run` to check them or `bash install.sh --fonts-only` to install them with confirmation. Reopen the GUI afterwards. Font availability does not guarantee glyph coverage.

Mouse options exposed in the GUI are Lantern (`lantern`), Wake (`wake`), Gravity (`gravity`), Sandworm (`sandworm`) and Off. Other CLI cursor modes remain experimental. CPU interaction is not supported in the current GUI configuration. The Interaction section displays an explanatory message when GPU mouse effects are unavailable. Local event capture (`--pointer events`) may intercept desktop clicks; `--pointer none` disables capture. Automatic capture is safer on generic Wayland.

## Sandstorm and Sandworm

Sandstorm is a GPU-only background that simulates the appearance of migrating
desert dunes, fine ripples, windblown sand and atmospheric gusts. In Appearance,
select Sandstorm; in Colors → Gradient, select Spice Storm for the warm desert
palette. Spice Storm is also available with other GPU backgrounds.

### Sandstorm controls

These controls appear when Sandstorm is selected:

| Control | CLI option | Range | Default | Description |
|---|---|---:|---:|---|
| Dune scale | `--sandstorm-scale` | 0.5–3.0 | 1.0 | Higher values produce larger dunes. |
| Wind speed | `--sandstorm-wind` | 0–3.0 | 1.0 | Controls wind-driven motion independently of terrain migration. |
| Storm intensity | `--sandstorm-storm` | 0–2.0 | 1.0 | Controls atmospheric dust, gusts and sand streams. |
| Sand density | `--sandstorm-density` | 0–2.0 | 1.0 | Controls visible airborne sand and streams. |

Wind speed 0 stops wind-driven advection, not the slow terrain migration.
Storm intensity 0 reduces atmospheric effects but does not remove all sand;
use Sand density to control the fine airborne grains separately.

### Sandworm interaction

Select Sandworm in Interaction with a GPU effect. Cursor movement raises
and displaces the field and generates a fading trail of sand-like ridges and
airborne grains. Faster movement produces a longer trail and stronger sand
emission. Pausing lets the existing trail fade rather than resetting it.
Large pointer jumps and cursor re-entry break the path.

Radius controls trail width; Fade (s) controls trail persistence within the
bounded history. Two extra controls appear when Sandworm is selected:

| Control | CLI option | Range | Default | Description |
|---|---|---:|---:|---|
| Sand Intensity | `--sandworm-intensity` | 0–2.0 | 1.0 | Controls airborne grain intensity; 0 removes the airborne sand while retaining the raised trail. |
| Sand Dispersion | `--sandworm-dispersion` | 0.25–2.0 | 1.0 | Controls lateral spread and wind drift. |

Sandworm uses Sandstorm's prevailing wind when both are active; on other GPU
backgrounds it uses its own default wind. Mouse capture must be supported and
enabled. On KDE Wayland, Local events may be needed, but it can intercept
desktop clicks; it is a restart-only setting.

Example for a fresh configuration:

```bash
python3 asciiwall.py --renderer gl --effect sandstorm --gradient spice-storm --cursor sandworm
```

To update a running GPU engine and save its settings:

```bash
python3 asciiwall.py --set effect=sandstorm gradient=spice-storm cursor=sandworm
python3 asciiwall.py --set sandstorm-wind=1.5 sandworm-intensity=1.2 sandworm-dispersion=0.8
```

All six new controls support live updates. Select **Apply and save** in the
Control Center to persist changes. If switching from CPU to GPU or changing
mouse capture, restart the engine. Saved settings override conflicting launch
arguments.

## Monitors and performance

Choose Independent, Extended or Primary under Settings, then restart. Extended GPU rendering uses shared coordinates and timing, without a single oversized framebuffer. Mixed display scales may cause discontinuities. Physical monitor changes require a restart.

Performance shows rendered FPS, CPU-side draw time, renderer, monitor samples, CPU and RAM. It refreshes every second. Rendered FPS is not compositor presentation FPS; draw time is not actual GPU execution time. Reduce FPS or increase font size if performance is poor. Example: `python3 asciiwall.py --renderer gl --effect ribbon --fps 30 --font-size 16`.

## Gaming Mode (experimental)

Gaming Mode is available in its dedicated sidebar section on KDE Plasma Wayland with the GPU renderer and Qt D-Bus command-line tool (`qdbus6` or `qdbus`). It is disabled by default and does not affect CPU rendering.

| Mode | Behavior |
|---|---|
| Off | Normal rendering |
| Pause affected monitor | Suspend rendering on monitors intersecting a fullscreen window |
| Pause all monitors | Suspend rendering on every monitor while fullscreen is detected |
| Limit affected monitor to 5 FPS | Reduce rendering on affected monitors using a dedicated timer |

Select a mode and a Resume delay (0, 1, 3 or 5 seconds; default 1), then click **Apply and save**. The delay applies when fullscreen ends, not when the connection fails. Status is displayed in the Gaming Mode section. The bridge checks script availability every five seconds, restores normal rendering on detected failure and attempts reconnection after approximately 30 seconds. A valid KWin report is required before fullscreen handling resumes. The watchdog cannot reliably detect a script that remains loaded but silently stops reporting events.

CLI example: `python3 asciiwall.py --renderer gl --gaming-mode reduce --gaming-resume-delay 1`.

## Live settings

```bash
python3 asciiwall.py --set palette=mint speed=0.6
python3 asciiwall.py --set
python3 asciiwall.py --set reset
```

Settings are stored in `$XDG_CONFIG_HOME/asciiwall/live.conf` (default `~/.config/asciiwall/live.conf`). Saved settings override conflicting startup arguments. Preserve the configuration when updating. Renderer, monitor layout, pointer backend, FPS and other startup-only settings require a restart. See `--help` for the complete CLI reference.

## Desktop integration

In KDE, create an application launcher using the absolute path to `asciiwall-gui.py`. Example desktop entry (replace `/absolute/path/AsciiWall` with your actual directory):

```ini
[Desktop Entry]
Type=Application
Name=AsciiWall Control Center
Exec=python3 /absolute/path/AsciiWall/asciiwall-gui.py
Path=/absolute/path/AsciiWall
Icon=preferences-desktop-wallpaper
Terminal=false
Categories=Settings;Utility;
```

Save as `~/.local/share/applications/asciiwall.desktop`.

Enable **Settings > Start automatically on login** in the Control Center, or accept the optional installer prompt. The entry is stored in `$XDG_CONFIG_HOME/autostart/asciiwall.desktop` (default `~/.config/autostart/asciiwall.desktop`). The wallpaper starts after a three-second delay; the Control Center does not open. The toggle takes effect immediately for future logins. Use Apply and save for live settings and Start / restart to update startup-only settings in a managed entry. Existing recognized manual entries are preserved until explicitly disabled or replaced. No sudo is needed. Moving the installation requires recreating the entry.

CLI: `python3 asciiwall_autostart.py enable`, `disable` or `status`. Enable accepts optional engine arguments after `--`.

## Compatibility and troubleshooting

Fedora KDE Plasma Wayland is the user-tested environment. Standalone windows may cover desktop icons. Arch and other distributions are not graphically validated. GNOME/Mutter Wayland does not implement wlr-layer-shell; fallback behavior is not guaranteed. Hyprland and Sway support layer shell but are untested here. X11 desktop-window behavior is intended but untested.

- Missing dependencies: run `--doctor` and inspect the installer command.
- Permission denied: launch with `python3`, not sudo.
- Unexpected effect: inspect saved settings with `--set`; reset only if you want to discard them.
- Mouse interferes with clicks: switch to `none` and restart.
- Low FPS: check renderer, resolution, font size and frame rate.
- Duplicate or stale engine: close the GUI and run `pkill -f '[a]sciiwall.py'` before restarting.
- Autostart failure: check absolute paths and desktop entry settings.

The experimental KDE Native plugin is not included. The current package is alpha software.

## Experimental GPU finishes

Choose Finish in Appearance and a gradient card in Colors → Gradient, or use `--set finish=bayer gradient=retrowave`. Available finishes: legacy, plain, chars, hybrid, grain, grad, bayer, dots, blue-noise. Legacy respects the existing mark option. Gradient off restores the standard palette. Gradient overrides ink/accent; custom background remains available. CPU effects ignore both settings. Restart the engine once after installing this update.


## Experimental finish controls

Blue Noise uses a static 128×128 threshold texture adapted from upstream. Finish intensity blends the selected finish with the smooth field; the optional Bayer or Blue Noise overlay has a separate mix amount. Wake is a speed-sensitive pointer distortion (GPU only). Ripple remains a separate background effect. Six additional character ramps are selectable in Appearance. Initial GPU execution and performance were tested on Fedora KDE Wayland with two monitors; other environments remain unverified.

### Control Center interface update

The Colors section contains static standard palette cards and multicolor gradient swatches. Appearance offers categorized character sets with static glyph samples; custom text remains supported. Finish descriptions and intensity labels adapt to the selected finish. Controls that do not apply to the selected rendering mode are hidden or disabled without clearing their saved values. No animated previews are used.

### Color selection

Selecting a Standard palette disables the gradient. Selecting a Gradient palette overrides primary and accent colors; a custom background still applies. Custom color fields remain saved when switching palettes. Palette previews are static.

### Optional recommended fonts

The font chooser marks missing recommended families as Not installed. Installed names use their own font as a static preview. Run `bash install.sh --fonts-only` to check and optionally install recommended fonts from distribution repositories; add `--dry-run` to preview without changes. Reopen the Control Center after installing fonts. Package availability varies by distribution. Font family availability does not guarantee coverage of every character. Custom font names remain supported.

### Removed effects
Saved configurations using Swell or Estuary fall back to Fluid, Shockwave to Ripple, and Zine to Topographic. Select and save a new effect in the Control Center to persist the replacement. Removed names are no longer accepted as new CLI effect selections.


### Constellation — Storage Reactive

In Appearance, select Constellation and choose a connection density source: Static (default), Combined, System or Selected. Selected accepts a mounted filesystem path. Refresh intervals: 5, 15, 30 or 60 seconds. Higher usage increases connection reach; unavailable readings fall back to Static. Combined uses capacity-weighted mounted local block filesystems, excluding common boot, loop and removable mounts on a best-effort basis. No file scanning or additional dependencies.

```sh
python3 asciiwall.py --set effect=constellation storage-mode=combined storage-interval=30
```


## Named custom color presets

Open Colors → Custom, choose the character, accent and background colors, enter a name and click Save preset. Saved cards appear below the Standard palettes and in Custom. Click a card to load it, then Apply and save. Loading a custom preset disables the gradient. Rename, replace and delete presets in Custom. Presets are stored in `$XDG_CONFIG_HOME/asciiwall/color-presets.json` (default `~/.config/asciiwall/color-presets.json`) and survive Restore defaults.

## Gradient collection

Matrix, Retrowave, Cyberpunk, Vaporwave, Miami, Aurora, Inferno, Glacier, Toxic, Nebula, Deep Ocean, Dracula, Nord, Solarized, Autumn, Prism and Spice Storm. These are themed ramps, not official theme implementations. Legacy gradient identifiers are accepted as aliases where applicable.

## Gravity controls

Radius sets the spatial influence; Gravity Strength controls bending; Core Compression controls the compressed center; Ring Intensity controls ring brightness; Smoothness controls cursor response smoothing. The legacy `--gravity-horizon` option remains supported (`--gravity-core-compression` is an alias). Legacy cursor names `ripple`, `resonance` and `fluid` resolve to Wake.

## Software Updates

The Updates section displays the installed version and a formatted, read-only changelog loaded from the local `CHANGELOG.md` file. The changelog is available offline and has independent scrolling. Release requests use a 30-second timeout.

The Updates section contains automatic checks, pre-release filtering and manual checks. Review release notes before installing. Updates require Git, a clean main checkout and a compatible fast-forward release from the official repository. Archive installations require manual updates. A backup branch preserves the previous commit. Restart the Control Center and wallpaper manually after success. To preview the dialog without installing or changing update preferences, launch with `ASCIIWALL_TEST_UPDATE=1 python3 asciiwall-gui.py` and use the preview button.
