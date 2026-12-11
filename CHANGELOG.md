# Changelog

## Unreleased — repository cleanup

- Consolidate distribution installers into one script, retaining Fedora and Arch dependency lists and adding experimental APT, Zypper and XBPS branches.
- Consolidate English documentation, remove redundant text files, and retain the existing license notice.
- Document outstanding provenance and compatibility checks.
- No rendering or GUI behavior changes in this cleanup.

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

## Experimental GPU finishes

- Add independent plain, chars, hybrid, grain, grad, Bayer and dots finishes; legacy is the default.
- Add 20 optional five-stop GPU palettes from asciify-engine.
- Keep existing effects and CPU rendering unchanged.


## Experimental finish controls

Blue Noise uses a static 128×128 threshold texture adapted from upstream. Finish intensity blends the selected finish with the smooth field; the optional Bayer or Blue Noise overlay has a separate mix amount. Ripple is a local animated pointer distortion (GPU only). Six additional character ramps are selectable in Details. GPU execution and performance require local testing.
