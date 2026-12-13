# Security Policy

## Project Status

AsciiWall is experimental alpha software. Security improvements are
implemented on a best-effort basis.

The project has not undergone an independent professional security audit.

## Supported Versions

Security fixes are intended for the latest published release and the
active development branch. Older releases are not actively maintained.

## Reporting Vulnerabilities

Report suspected vulnerabilities privately to the repository maintainer
through GitHub.

Please include:

- The affected AsciiWall version.
- Your Linux distribution and desktop environment.
- A description of the suspected vulnerability.
- Steps to reproduce the issue.
- Relevant logs with sensitive information removed.

Do not publish credentials, personal information or sensitive logs in
public issues.

There is no guaranteed security response or resolution timeline.

## Security Measures

AsciiWall includes:

- Update eligibility and repository origin validation.
- HTTPS GitHub API request and redirect restrictions.
- Bounded release API responses.
- Candidate source syntax and required asset validation.
- Fast-forward-only automatic updates.
- Backup branches and automatic rollback on registration failures.
- Hyprland socket ownership and peer credential checks.
- Automated regression tests and static analysis checks.

## Security Limitations

- Updates rely on the official repository and GitHub infrastructure.
- Cryptographic release signature verification is not implemented.
- Source syntax validation does not establish that code is safe.
- Static analysis cannot detect every possible vulnerability.
- Automatic rollback cannot guarantee recovery from every failure.
- Hyprland security changes require additional runtime validation.

## Safe Operation

Run the wallpaper engine and Control Center as a normal user.

Elevated privileges are needed only for system dependency installation.

Review installation commands before executing them and obtain releases
from the official AsciiWall repository.
