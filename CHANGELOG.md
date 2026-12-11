# Changelog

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

