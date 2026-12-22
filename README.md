# AsciiWall

<img src="assets/asciiwall.png" width="128" alt="AsciiWall icon">

A GPU-accelerated animated ASCII wallpaper engine for Linux, built with Python, GTK3, Cairo and OpenGL.

AsciiWall transforms your desktop into a customizable, animated ASCII environment with real-time visual effects, interactive lighting and extended multi-monitor support.

**Development status:** Experimental alpha — v0.2.6-alpha

## AI-generated development

All development of AsciiWall was carried out using artificial intelligence (AI) tools, under the direction of 4F686167, who defined the requirements, tested the software and provided feedback. The code and documentation were generated and revised using AI rather than manually authored by the maintainer. This does not imply that all material is original or free of third-party rights.

The project is inspired by [asciify-engine](https://github.com/ayangabryl/asciify-engine) by ayangabryl. It is independent and is not an official port or endorsed by the upstream author. See [CREDITS.md](CREDITS.md) for attribution and provenance limitations.

## Features

- 16 GPU-accelerated visual effects, including Sandstorm.
- Additional CPU-rendered effects.
- 12 standard palettes, 17 gradient palettes and named custom presets.
- Custom colors and monospace fonts.
- Extended multi-monitor rendering.
- Portrait and landscape monitor support.
- Lantern, Wake, Gravity and Sandworm cursor interactions.
- Real-time configuration updates.
- Graphical Control Center.
- Static color palette swatches.
- GPU and CPU effect identification.
- Built-in performance monitoring.
- Experimental KDE Wayland Gaming Mode with fullscreen-aware pause, FPS limiting and recovery.
- Configurable frame rate, opacity, density and animation speed.

## Security and Code Quality

AsciiWall includes automated regression tests and continuous integration
through GitHub Actions.

The v0.2.5-alpha update introduced hardened update validation, improved
socket handling, clearer source code and static analysis regression checks.

| Static analysis | Before | After |
| --- | ---: | ---: |
| Ruff findings | 43 | 10 |
| Bandit findings | 30 | 25 |
| Bandit high-severity findings | 0 | 0 |

These results describe the development audit and do not guarantee that
the software is free of vulnerabilities.

Clean installation, GPU rendering, multi-monitor operation, local update
installation and automatic rollback were tested on Fedora KDE Wayland.

See [SECURITY.md](SECURITY.md) for vulnerability reporting and security
limitations.

## Automated Tests

Run the 26-test headless regression suite from the repository directory:

    python3 -m unittest discover -s tests -v

Development dependencies and static analysis tools are not required for
normal wallpaper operation.

Continuous integration checks Python syntax, regression tests, asset
integrity and static analysis findings.

## Installation

Clone or download this repository into a permanent directory.

Run the automatic installer:

```bash
bash install.sh
```

The installer automatically detects supported Linux distributions and installs the required dependencies.

The installer includes DNF, Pacman, APT, Zypper and XBPS branches. Fedora and Arch dependency lists are retained from the previous installers; the new branches and graphical compatibility are not yet validated. Use `bash install.sh --dry-run` to inspect the package command.

If the required dependencies are already installed, there is no need to run the installer again.

## Getting Started

Launch the Control Center:

```bash
python3 asciiwall-gui.py
```

Launch the wallpaper directly:

```bash
python3 asciiwall.py --renderer gl --effect ribbon --pointer events
```

Run system diagnostics:

```bash
python3 asciiwall.py --doctor
```

List available effects:

```bash
python3 asciiwall.py --list
```

The Control Center and wallpaper engine do not require root privileges.

## Control Center

The Control Center provides seven sections through native sidebar navigation:

- **Appearance:** effects, finishes, characters, fonts and expandable advanced controls.
- **Colors:** Standard, Gradient and Custom color pages.
- **Interaction:** cursor effects and advanced mouse controls.
- **Settings:** renderer, monitors, FPS and advanced engine settings.
- **Gaming Mode:** fullscreen-aware rendering controls, resume delay and live gaming status.
- **Performance:** real-time engine statistics and resource monitoring.
- **Updates:** release checks, update preferences and integrated offline changelog.

Most visual settings can be applied without restarting the wallpaper.

Settings marked with an asterisk require an engine restart.

The Control Center can be closed and reopened without interrupting the wallpaper.

## Rendering

AsciiWall supports two rendering backends:

| Renderer | Description |
|---|---|
| GPU / OpenGL | Recommended for smooth animations and multi-monitor setups. |
| CPU / Cairo | Alternative rendering backend with potentially lower performance. |
| Automatic | Selects a renderer based on the active effect. |

Effects are identified by their supported rendering backend in the Control Center.

The Contour effect supports both CPU and GPU rendering. Automatic mode uses its CPU implementation by default. Select GPU / OpenGL to use its GPU implementation.

GPU rendering is recommended for the best experience.

## Multi-Monitor Support

AsciiWall provides three monitor layouts:

- **Independent:** each monitor displays its own animation.
- **Extended:** a continuous animation spans multiple monitors.
- **Primary only:** renders the wallpaper exclusively on the primary monitor.

Extended mode uses shared coordinates and animation timing without allocating a single oversized framebuffer.

Mixed portrait and landscape monitor configurations are supported and have been tested on KDE Plasma with Wayland.

Extended rendering is currently limited to compatible GPU effects. Field and CPU-rendered effects use independent rendering.

Changes to monitor layout or physical display configuration require an engine restart.

## Mouse Interaction

The currently available interaction modes are:

- **Lantern:** highlights the animated wallpaper around the cursor.
- **Wake:** persistent expanding waves following cursor movement (GPU).
- **Gravity:** spatial distortion with a compressed ASCII core and adjustable ring (GPU).
- **Sandworm:** a moving raised trail with windblown sand, responsive to cursor speed (GPU).
- **Off:** disables cursor interaction.

Trail, Fluid and Automatic interaction modes are temporarily unavailable while their visual quality and performance are being improved.

CPU-rendered effects do not currently support mouse interaction.

## Sandstorm

Sandstorm is a GPU desert effect with migrating dunes, surface ripples and
drifting sand. Select **Sandstorm** in Appearance, **Spice Storm** in
Colors → Gradient and optionally **Sandworm** in Interaction.

Sandstorm has four live controls: Dune scale, Wind speed, Storm intensity and
Sand density. Sandworm adds Sand Intensity and Sand Dispersion, and uses the
existing Radius and Fade controls. When combined, Sandworm follows the
prevailing wind of Sandstorm. Mouse capture must be available for the
interaction to respond.

For a fresh configuration:

```bash
python3 asciiwall.py --renderer gl --effect sandstorm --gradient spice-storm --cursor sandworm
```

Saved live settings take precedence over conflicting startup options.
Use the Control Center to change and save existing configurations. See the
[user manual](MANUAL_ASCIIWALL.md#sandstorm-and-sandworm) for control ranges and CLI examples.

## Font Customization

The Control Center detects installed monospace fonts and allows custom font selection.

Recommended fonts are JetBrains Mono, Hack, Liberation Mono, DejaVu Sans Mono, Noto Sans Mono, Noto Sans CJK JP and Noto Sans Symbols 2. Missing recommended families are marked **Not installed** in the chooser. Fonts are optional; the installer asks before installing them from distribution repositories. Use `bash install.sh --fonts-only --dry-run` to check availability or `bash install.sh --fonts-only` to install missing families. Reopen the GUI afterwards. Font availability does not guarantee glyph coverage. Non-Fedora package mappings remain unverified.

## Performance

The Performance section provides real-time information about:

- Rendered FPS per monitor.
- CPU usage.
- RAM usage.
- CPU-side drawing time.
- Active rendering backend.
- Monitor activity.
- Wallpaper engine status.

Statistics are refreshed every second.

### Tested Configuration

| Component | Configuration |
|---|---|
| Operating system | Fedora Linux |
| Desktop environment | KDE Plasma |
| Display server | Wayland |
| Renderer | OpenGL |
| Graphics hardware | AMD |
| Displays | Two 1080p monitors |
| Orientation | Landscape and portrait |
| Monitor layout | Extended |

### Observed Performance

| Metric | Observed value |
|---|---:|
| Monitor 1 | 60 FPS |
| Monitor 2 | 60 FPS |
| CPU usage | Varies with effect and configuration |
| RAM usage | Approximately 147 MiB |
| CPU-side drawing time | Approximately 0.08 ms |

These measurements represent a specific test configuration and may vary depending on hardware, effects and settings.

Rendered FPS does not necessarily represent compositor presentation FPS. CPU-side drawing time does not measure actual GPU execution time.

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

## Compatibility

AsciiWall is designed for Linux desktop environments.

KDE Plasma with Wayland is currently the primary tested environment.

Compatibility with other distributions, desktop environments and compositors may vary.

See the [user manual](MANUAL_ASCIIWALL.md) for compatibility details.

## Configuration

User configuration files are stored in:

```text
~/.config/asciiwall/
```

Preserve this directory when updating AsciiWall to retain your personal settings.

Real-time configuration changes can also be applied through the command line:

```bash
python3 asciiwall.py --set palette=lavender
```

## Updating

Stop existing wallpaper instances before replacing engine files:

```bash
pkill -f '[a]sciiwall.py'
```

Update the project:

```bash
git pull --ff-only
python3 asciiwall_updates.py --register
```

Launch the Control Center again:

```bash
python3 asciiwall-gui.py
```

Reinstalling dependencies is not necessary unless the requirements have changed.

## Known Limitations

- Standalone wallpaper windows may cover KDE desktop icons.
- Event-based mouse capture may interfere with desktop clicks.
- CPU effects may experience reduced frame rates.
- Extended mode is not available for every effect.
- Mixed display scaling may cause character-grid discontinuities.
- Static palette swatches do not reproduce the OpenGL effects.
- Compatibility with additional Linux environments is still being evaluated.

## Roadmap

- Further memory optimization.
- Expand fullscreen detection compatibility beyond KDE Wayland.
- Improved cursor interaction effects.
- Additional GPU-accelerated effects.
- Migration of CPU effects to OpenGL.
- Expanded Linux distribution support.
- GPU utilization and VRAM monitoring.
- Improved desktop integration.

## Documentation

- [User Manual](MANUAL_ASCIIWALL.md)
- [Changelog](CHANGELOG.md)
- [Credits](CREDITS.md)

## Credits

Inspired by [asciify-engine](https://github.com/ayangabryl/asciify-engine).

See [CREDITS.md](CREDITS.md) for additional attribution.

## Project Status

AsciiWall is an experimental project under active development. AI-generated code may contain defects; review it before use.

Features, performance and compatibility may change in future releases.

## Experimental GPU finishes

Independent display finishes and optional multicolor gradient palettes are available in the Appearance and Colors sections, respectively. Example: `python3 asciiwall.py --effect ribbon --finish bayer --gradient retrowave`. Defaults preserve the previous rendering. These features are experimental and GPU-only.


## Experimental finish controls

Blue Noise uses a static 128×128 threshold texture adapted from upstream. Finish intensity blends the selected finish with the smooth field; the optional Bayer or Blue Noise overlay has a separate mix amount. Wake is a speed-sensitive pointer distortion (GPU only). Ripple remains a separate background effect. Six additional character ramps are selectable in Appearance. Initial GPU execution and performance were tested on Fedora KDE Wayland with two monitors; other environments remain unverified.

### Control Center interface update

The Colors section contains static standard palette cards and multicolor gradient swatches. Appearance offers categorized character sets with static glyph samples; custom text remains supported. Finish descriptions and intensity labels adapt to the selected finish. Controls that do not apply to the selected rendering mode are hidden or disabled without clearing their saved values. No animated previews are used.

### Color selection

Selecting a Standard palette disables the gradient. Selecting a Gradient palette overrides primary and accent colors; a custom background still applies. Custom color fields remain saved when switching palettes. Palette previews are static.


### Constellation — Storage Reactive

In Appearance, select Constellation and choose a connection density source: Static (default), Combined, System or Selected. Selected accepts a mounted filesystem path. Refresh intervals: 5, 15, 30 or 60 seconds. Higher usage increases connection reach; unavailable readings fall back to Static. Combined uses capacity-weighted mounted local block filesystems, excluding common boot, loop and removable mounts on a best-effort basis. No file scanning or additional dependencies.

```sh
python3 asciiwall.py --set effect=constellation storage-mode=combined storage-interval=30
```

### Automatic startup

Enable **Settings > Start automatically on login** in the Control Center or accept the optional installer prompt. Uses per-user XDG Autostart; no root privileges required. See the manual for details.


## Named custom color presets

Open Colors → Custom, choose the character, accent and background colors, enter a name and click Save preset. Saved cards appear below the Standard palettes and in Custom. Click a card to load it, then Apply and save. Loading a custom preset disables the gradient. Rename, replace and delete presets in Custom. Presets are stored in `$XDG_CONFIG_HOME/asciiwall/color-presets.json` (default `~/.config/asciiwall/color-presets.json`) and survive Restore defaults.

## Gradient collection

Matrix, Retrowave, Cyberpunk, Vaporwave, Miami, Aurora, Inferno, Glacier, Toxic, Nebula, Deep Ocean, Dracula, Nord, Solarized, Autumn, Prism and Spice Storm. These are themed ramps, not official theme implementations. Legacy gradient identifiers are accepted as aliases where applicable.

## Gravity controls

Radius sets the spatial influence; Gravity Strength controls bending; Core Compression controls the compressed center; Ring Intensity controls ring brightness; Smoothness controls cursor response smoothing. The legacy `--gravity-horizon` option remains supported (`--gravity-core-compression` is an alias). Legacy cursor names `ripple`, `resonance` and `fluid` resolve to Wake.

## Software updates

The Updates section provides automatic and manual GitHub release checks, pre-release filtering and an integrated offline changelog. Automatic checks on startup are optional. Review release notes before approving an update. Installation requires Git, a clean checkout on `main` from the official repository, and a fast-forward release containing a matching `VERSION`. A backup branch is created before installation; local settings and presets are stored separately. Archive installations can check for releases but must be updated manually. Restart the Control Center and wallpaper after installation. Development branches are protected.
