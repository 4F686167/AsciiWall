# Changelog

## v0.2.3-alpha — Gaming & Performance Update

- Add experimental KDE Wayland GPU Gaming Mode with per-monitor pause, all-monitor pause and 5 FPS limiting.
- Add configurable resume delay, persistent settings and live status.
- Add script availability monitoring, fail-safe rendering recovery and automatic reconnection.
- Reduce redundant OpenGL uniform updates and Python-side rendering overhead; reuse glyph atlas data.
- Use a dedicated timer for reduced-FPS Gaming Mode and suspend frame callbacks while paused.
- Document platform requirements and watchdog limitations.
- Functional testing on Fedora KDE Wayland with two monitors; performance gains are not guaranteed across configurations.

## v0.2.2-alpha — Branding & Update Manager

- Add permanent AW icon and versioned launcher/title.
- Register content-addressed icons and refresh desktop caches.
- Add optional release checks, pre-release filtering, release notes and explicit update confirmation.
- Display last successful check and provide a non-installing dialog preview.
- Protect development checkouts and preserve local configuration.

## v0.2.1-alpha — Interaction & Customization Update

- Remove Swell, Estuary, Shockwave and Zine, with saved-effect migration.
- Redesign Constellation and add optional storage-reactive connection density.
- Add optional XDG autostart and Control Center integration.
- Cache GL uniforms, reuse duplicate glyph rasterizations, skip redundant empty trail uploads, detach linked shaders and reduce buffer copies and duplicate cleanup.
- Add Wake and Gravity with a compressed ASCII singularity core; retain Lantern and Off. Legacy cursor aliases remain supported.
- Add English setting descriptions throughout the Control Center.
- Replace the gradient collection with 16 themed multicolor ramps and legacy aliases.
- Add named persistent custom color presets with static previews below Standard palettes and management in Custom.
- Reject malformed hexadecimal colors and handle temporary preset-file cleanup failures.
- Refresh README and manual.

## v0.2.0-alpha — release candidate 2

- Add nine GPU finishes (including Legacy), 20 gradient palettes, Blue Noise dithering, finish intensity and optional dither overlay.
- Add six character ramps and interactive Ripple; retain Flashlight and Off.
- Consolidate the Control Center into five tabs with static palette and font previews and expandable advanced settings.
- Add optional font installation and availability checks through Fontconfig.
- Scope GUI process discovery to the current script path; expand CLI catalog and consolidate documentation.
- Consolidate distribution installers. Fedora KDE Wayland with two monitors was tested by the maintainer during development; other distributions and the RC2 changes still require runtime validation.

## Earlier development milestones

- Standalone GTK/OpenGL engine and GTK Control Center; single-instance protection and illustrative previews.
- GPU presets including Topographic, Ribbon and Zine; manual BPM controls.
- Live settings validation, diagnostics, and OpenGL resource cleanup.
- Extended monitor layout, performance statistics, font selection, GPU/CPU effect labels and flashlight brightness fixes.
- Experimental native KDE integration removed from the standalone package.

Earlier version numbering and detailed historical test claims are not independently verified in this cleanup.

## Repository audit update

- Translate CLI help and selected diagnostic messages into English; some internal comments and messages remain untranslated.
- Allow installer dry-run as root without installing anything; real installation still requires a normal user.
- Verify parser defaults, palette and character tables, shader strings and unchanged GUI against the preceding cleanup archive.
- Simulate all five package-manager branches; package availability and actual installation remain unverified.



### Constellation — Storage Reactive

In Appearance, select Constellation and choose a connection density source: Static (default), Combined, System or Selected. Selected accepts a mounted filesystem path. Refresh intervals: 5, 15, 30 or 60 seconds. Higher usage increases connection reach; unavailable readings fall back to Static. Combined uses capacity-weighted mounted local block filesystems, excluding common boot, loop and removable mounts on a best-effort basis. No file scanning or additional dependencies.

```sh
python3 asciiwall.py --set effect=constellation storage-mode=combined storage-interval=30
```
