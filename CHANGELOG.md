# Changelog

## v0.2.6-alpha — Sandstorm Update

### New effects and colors
- Add Sandstorm, a GPU-accelerated desert landscape with migrating dunes, wind-shaped surface ripples, drifting dust and atmospheric gusts.
- Add the Spice Storm gradient, a five-color ramp of deep brown, copper and warm sand tones.
- Add Sandworm, a GPU cursor interaction that displaces the field into a raised trail with highlights, shadows and localized airborne grains.
- Make Sandworm trail length and sand emission responsive to cursor movement; preserve the existing trail during pauses and let it fade naturally.
- Prevent Sandworm from drawing a continuous path across large pointer jumps or re-entry.

### Customization
- Add Dune scale, Wind speed, Storm intensity and Sand density controls in Appearance when Sandstorm is selected.
- Add Sand Intensity and Sand Dispersion controls in Interaction when Sandworm is selected, alongside radius and fade time.
- Synchronize Sandworm's prevailing wind and wind drift with Sandstorm's Wind speed setting when both effects are active.
- Keep the new controls live-editable and persistent without adding runtime dependencies.

### Validation
- Add eight headless regression tests covering GPU selection, configuration limits, saved settings, pause and expiry behavior, discontinuities and speed-dependent trail length. The suite now contains 26 tests.
- Compile all 16 GPU field shaders and the display shader for OpenGL 3.3 and OpenGL ES 3.0 in an offscreen Mesa environment.
- Verify that all six new controls affect the rendered field and that the expired Sandworm trail disappears.
- New effects were iterated on Fedora KDE Wayland with two monitors; offscreen checks do not substitute for physical GPU, compositor or performance testing. Other environments remain unverified.

## v0.2.5-alpha — Security & Code Quality Update

### Security
- Restrict update API requests and redirects to the official GitHub API.
- Limit release API response size and validate response structure.
- Harden Git executable resolution and update eligibility checks.
- Verify candidate Python syntax, required assets and checkout consistency before installation.
- Harden Hyprland socket ownership, permissions and peer credential checks.
- Bound Hyprland socket communication time and response size.

### Interface
- Display an explanatory message when GPU mouse interaction controls are unavailable.
- Update interaction control visibility when the selected effect or renderer changes.

### Code Quality
- Extract the embedded Blue Noise texture into a dedicated binary asset.
- Improve source readability, imports and resource management.
- Improve exception handling and diagnostic messages.
- Fix CPU renderer pointer handling.
- Reduce Ruff findings from 43 to 10.
- Reduce Bandit findings from 30 to 25, with no high-severity findings in the final Stage 3 audit.

### Testing and Continuous Integration
- Add 18 automated regression tests.
- Add GitHub Actions continuous integration.
- Add Python syntax checks and static analysis regression checks.
- Validate clean installation and Control Center functionality.
- Validate GPU rendering, mouse interaction and extended multi-monitor operation.
- Validate local update installation, backup creation and automatic rollback.
- Verify configuration and custom preset preservation using SHA-256 checksums.

### Validation Scope
- Runtime testing performed on Fedora KDE Wayland with two monitors.
- Update and rollback integration tested using controlled local Git repositories.
- Hyprland runtime compatibility and other Linux distributions require further validation.
- Static analysis results do not constitute a guarantee of security.

## v0.2.4-alpha — Interface & Usability Update

- Redesign the Control Center with native sidebar navigation.
- Organize settings into seven dedicated sections: Appearance, Colors, Interaction, Settings, Gaming Mode, Performance and Updates.
- Add a dedicated Gaming Mode configuration page.
- Separate live performance monitoring from gaming settings.
- Add an integrated offline changelog with formatted headings, lists and code blocks.
- Improve content borders, spacing and scrollbar appearance.
- Preserve native system theme compatibility.
- Standardize character set display names while preserving internal identifiers.
- Display the installed version in the window title.
- Increase the update request timeout from 12 to 30 seconds.
- Preserve the existing rendering engine and monitor layout behavior.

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
