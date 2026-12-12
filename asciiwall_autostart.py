#!/usr/bin/env python3
"""Manage the per-user XDG autostart entry without GTK or root."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time

SCRIPT = Path(__file__).resolve().with_name('asciiwall.py')
HELPER = Path(__file__).resolve()
MARKER = 'X-AsciiWall-Managed=true'

def entry_path():
    base = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return base / 'autostart' / 'asciiwall.desktop'

def read_entry():
    try:
        return entry_path().read_text(encoding='utf-8')
    except FileNotFoundError:
        return ''

def owned(text):
    return MARKER in text.splitlines() or ('Name=AsciiWall Wallpaper' in text.splitlines() and str(SCRIPT) in text)

def enabled():
    text = read_entry()
    return owned(text) and 'Hidden=true' not in text.splitlines() and 'X-GNOME-Autostart-enabled=false' not in text.splitlines()

def quote(value):
    # Desktop Entry Exec quoting, followed by desktop string escaping.
    if any(c in value for c in '\n\r\x00'):
        raise ValueError('Unsupported newline or NUL in startup argument.')
    value = value.replace('%', '%%')
    value = ''.join('\\' + c if c in '\\"`$' else c for c in value)
    return ('"' + value + '"').replace('\\', '\\\\')

def configure(active, args=()):
    if os.getuid() == 0:
        raise PermissionError('Configure autostart as your normal user, not root.')
    path = entry_path()
    old = read_entry()
    if (path.exists() or path.is_symlink()) and not owned(old):
        raise ValueError('Existing autostart entry is not recognized; review it manually: ' + str(path))
    if not active:
        path.unlink(missing_ok=True)
        return
    command = ' '.join(quote(str(x)) for x in (sys.executable, HELPER, 'launch', '--', *args))
    content = '[Desktop Entry]\nType=Application\nName=AsciiWall Wallpaper\nComment=Animated ASCII wallpaper\nExec=' + command + '\nTerminal=false\n' + MARKER + '\n'
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(content)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['enable', 'disable', 'status', 'launch'])
    parser.add_argument('args', nargs=argparse.REMAINDER)
    ns = parser.parse_args()
    args = ns.args[1:] if ns.args[:1] == ['--'] else ns.args
    try:
        if ns.action == 'launch':
            time.sleep(3)
            os.chdir(SCRIPT.parent)
            os.execv(sys.executable, [sys.executable, str(SCRIPT), *args])
        elif ns.action == 'status':
            print('Autostart enabled.' if enabled() else 'Autostart disabled.')
        else:
            configure(ns.action == 'enable', args)
            print('Autostart enabled.' if ns.action == 'enable' else 'Autostart disabled.')
    except (OSError, ValueError) as exc:
        parser.exit(1, str(exc) + '\n')

if __name__ == '__main__':
    main()
