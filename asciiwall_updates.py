"""Release checks and conservative Git-based updates (no elevated privileges)."""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
REPO = 'https://github.com/4F686167/AsciiWall'
API = 'https://api.github.com/repos/4F686167/AsciiWall/releases?per_page=100'
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config')))/'asciiwall'/'updates.json'
VERSION = (ROOT/'VERSION').read_text().strip()

def key(tag):
    m = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)(?:[.-]?(\d+))?)?', tag)
    if not m: return None
    a,b,c,stage,n = m.groups()
    return int(a),int(b),int(c),{ 'alpha':0,'beta':1,'rc':2,None:3}[stage],int(n or 0)

def preferences():
    try:
        data=json.loads(CONFIG.read_text()); return {'auto':bool(data.get('auto',True)), 'pre':bool(data.get('pre',True)), 'skip':str(data.get('skip','')), 'last':str(data.get('last',''))}
    except (OSError,ValueError,AttributeError): return {'auto':True,'pre':True,'skip':'','last':''}

def save(data):
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=CONFIG.parent,delete=False) as f:
        tmp=Path(f.name); json.dump(data,f)
    try: tmp.replace(CONFIG)
    finally: tmp.unlink(missing_ok=True)

def validate_api_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.netloc != 'api.github.com':
        raise RuntimeError('Unexpected release API URL.')

class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_api_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def check(pre=True):
    validate_api_url(API)
    opener = build_opener(ReleaseRedirect())
    with opener.open(Request(API,headers={'Accept':'application/vnd.github+json','User-Agent':'AsciiWall-ControlCenter'}),timeout=30) as r:
        validate_api_url(r.geturl())
        payload = r.read(4_000_001)
    if len(payload) > 4_000_000:
        raise RuntimeError('Release response exceeds size limit.')
    releases = json.loads(payload)
    if not isinstance(releases, list):
        raise TypeError('Unexpected release response.')
    candidates=[r for r in releases if not r.get('draft') and (pre or not r.get('prerelease')) and key(r.get('tag_name','')) and key(r['tag_name'])>key(VERSION)]
    return max(candidates,key=lambda r:key(r['tag_name']),default=None)

def git(*args):
    executable = shutil.which('git', path=os.defpath)
    if not executable:
        raise RuntimeError('Git not found in system executable directories.')
    return subprocess.run([executable,'-C',str(ROOT),*args],check=True,capture_output=True,text=True,timeout=90).stdout.strip()

def eligible():
    if git('rev-parse','--show-toplevel') != str(ROOT): raise RuntimeError('Not a standalone Git checkout.')
    if git('branch','--show-current') != 'main': raise RuntimeError('Automatic installation requires the main branch. Development branches are protected.')
    if git('status','--porcelain','--untracked-files=all'): raise RuntimeError('Local changes detected. Commit or back them up first.')
    if git('remote','get-url','origin').rstrip('/') not in (REPO,REPO+'.git','git@github.com:4F686167/AsciiWall.git'): raise RuntimeError('Unexpected origin repository.')

def register():
    icon=ROOT/'assets'/'asciiwall.png'
    if not icon.is_file(): raise RuntimeError('Missing application icon.')
    # Content-addressed icon path avoids stale compositor icon caches.
    icon_id='asciiwall-'+hashlib.sha256(icon.read_bytes()).hexdigest()[:16]
    base=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))
    icon_dir=base/'icons'/'hicolor'/'512x512'/'apps'; icon_dir.mkdir(parents=True,exist_ok=True)
    installed_icon=icon_dir/(icon_id+'.png')
    installed_icon.write_bytes(icon.read_bytes())
    data=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))/'applications'; data.mkdir(parents=True,exist_ok=True)
    def quote(s): return '"'+str(s).replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('`','\\`').replace('%','%%')+'"'
    dest=data/'org.asciiwall.ControlCenter.desktop'
    dest.write_text(f'[Desktop Entry]\nType=Application\nName=AsciiWall Control Center {VERSION}\nComment=Animated ASCII wallpaper manager\nExec={quote(sys.executable)} {quote(ROOT/"asciiwall-gui.py")}\nIcon={installed_icon}\nTerminal=false\nCategories=Settings;Utility;\nStartupNotify=true\nStartupWMClass=org.asciiwall.ControlCenter\n')
    for command in (['gtk-update-icon-cache','-f','-t',str(base/'icons'/'hicolor')], ['kbuildsycoca6','--noincremental']):
        try: subprocess.run(command,check=False,timeout=15,capture_output=True)
        except (OSError,subprocess.TimeoutExpired): pass
    # Remove only the known legacy launcher pointing at this checkout.
    old=data/'asciiwall.desktop'
    if old.exists() and str(ROOT/'asciiwall-gui.py') in old.read_text(): old.unlink()

def install(tag):
    if not key(tag) or key(tag)<=key(VERSION): raise RuntimeError('Invalid update version.')
    eligible(); old=git('rev-parse','HEAD')
    git('fetch','--no-tags',REPO,'refs/tags/'+tag)
    target=git('rev-parse','FETCH_HEAD^{commit}')
    if git('show',target+':VERSION').strip()!=tag: raise RuntimeError('Release VERSION does not match its tag.')
    git('merge-base','--is-ancestor',old,target)
    for name in ('asciiwall.py','asciiwall-gui.py','asciiwall_updates.py','asciiwall_autostart.py','asciiwall_gaming.py'):
        # Parse without executing the candidate source.
        source = git('show',target+':'+name)
        tree = ast.parse(source, filename=name)
        compile(tree, name, 'exec')  # Syntax and scope validation only; never executed.
    git('cat-file','-e',target+':assets/asciiwall.png')
    if git('cat-file','-s',target+':assets/blue-noise-r8.bin') != '16384':
        raise RuntimeError('Invalid Blue Noise texture size in release.')
    eligible()
    if git('rev-parse','HEAD') != old:
        raise RuntimeError('Checkout changed during update. Try again.')
    git('branch','asciiwall-backup-'+old[:12],old) if not git('branch','--list','asciiwall-backup-'+old[:12]) else None
    try:
        git('merge','--ff-only',target)
        subprocess.run([sys.executable,str(ROOT/'asciiwall_updates.py'),'--register'],check=True,timeout=20)
    except Exception:
        if git('rev-parse','HEAD') != old: git('reset','--keep',old)
        register(); raise

if __name__=='__main__' and sys.argv[1:]==['--register']: register()
