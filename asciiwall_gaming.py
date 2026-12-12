"""Experimental event-driven KWin fullscreen bridge (GPU renderer)."""
import json
import os
import shutil
import subprocess
import tempfile
import time

XML = '''<node><interface name="org.asciiwall.Gaming"><method name="Report"><arg type="s" direction="in"/></method></interface></node>'''
SCRIPT = '''
function report() {
    const result = [];
    workspace.windowList().forEach(function(w) {
        if (!w.fullScreen || w.minimized) return;
        if (w.desktops && w.desktops.length && !w.desktops.some(function(d) { return d.id === workspace.currentDesktop.id; })) return;
        if (w.activities && w.activities.length && w.activities.indexOf(workspace.currentActivity) < 0) return;
        const g = w.frameGeometry;
        result.push([g.x, g.y, g.width, g.height]);
    });
    callDBus(DEST, "/org/asciiwall/Gaming", "org.asciiwall.Gaming", "Report", JSON.stringify(result));
}
function connectSignal(obj, name, callback) {
    if (obj[name] && obj[name].connect) obj[name].connect(callback);
}
function watch(w) {
    ["fullScreenChanged", "minimizedChanged", "outputChanged", "frameGeometryChanged", "desktopsChanged", "activitiesChanged"].forEach(function(n) { connectSignal(w,n,report); });
}
workspace.windowList().forEach(watch);
workspace.windowAdded.connect(function(w) { watch(w); report(); });
workspace.windowRemoved.connect(report);
connectSignal(workspace,"windowActivated",report);
connectSignal(workspace,"currentDesktopChanged",report);
connectSignal(workspace,"currentActivityChanged",report);
report();
'''

def overlaps(geo, rect):
    x,y,w,h = rect
    return min(geo.x+geo.width,x+w)>max(geo.x,x) and min(geo.y+geo.height,y+h)>max(geo.y,y)

class Gaming:
    def __init__(self, args, walls, GLib):
        self.args, self.walls, self.GLib = args, walls, GLib
        self.bus = None
        self.reg = 0
        self.plugin = 'asciiwall-gaming-' + str(os.getpid())
        self.owner = None
        self.rects = []
        self.ready = False
        self.watch_id = 0
        self.qdbus = shutil.which('qdbus6') or ('/usr/lib64/qt6/bin/qdbus' if os.path.isfile('/usr/lib64/qt6/bin/qdbus') else shutil.which('qdbus'))
        self.mode = 'off'
        self.deadlines = {}
        self.timer = 0
        self.delay = args.gaming_resume_delay
        self.path = None
        self.health_timer = 0
        self.health_pending = False
        self.generation = 0
        self.started = 0
        self.attempt = 0
        self.retry_at = 0
        self.sync()

    def command(self, path, method, *args):
        return subprocess.check_output([self.qdbus,'org.kde.KWin',path,method,*args], text=True, timeout=3).strip()

    def sync(self):
        mode = self.args.gaming_mode
        if mode == self.mode and self.delay == self.args.gaming_resume_delay: return
        self.delay = self.args.gaming_resume_delay
        self.deadlines.clear()
        self.mode = mode
        if mode == 'off': self.close(); return
        if not self.health_timer:
            self.health_timer = self.GLib.timeout_add(5000, self.health_check)
        if self.bus is not None: self.apply(); return
        self.connect()

    def connect(self):
        self.started = time.monotonic()
        self.attempt += 1
        self.plugin = f"asciiwall-gaming-{os.getpid()}" + (f"-{self.attempt}" if self.attempt > 1 else "")
        print("[Gaming Mode] Connecting:", self.plugin, flush=True)
        if not self.qdbus or os.environ.get('XDG_SESSION_TYPE') != 'wayland': return
        try:
            from gi.repository import Gio, GLib
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            reply = self.bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','GetNameOwner',GLib.Variant('(s)',('org.kde.KWin',)),None,Gio.DBusCallFlags.NONE,2000,None)
            self.owner = reply.unpack()[0]
            self.watch_id = Gio.bus_watch_name_on_connection(self.bus, "org.kde.KWin", Gio.BusNameWatcherFlags.NONE, None, self.owner_lost)
            self.node = Gio.DBusNodeInfo.new_for_xml(XML)
            self.reg = self.bus.register_object('/org/asciiwall/Gaming',self.node.interfaces[0],self.receive,None,None)
            with tempfile.NamedTemporaryFile(mode='w',suffix='.js',delete=False) as f:
                self.path=f.name
                f.write('const DEST = '+json.dumps(self.bus.get_unique_name())+';\n'+SCRIPT)
            sid=int(self.command('/Scripting','org.kde.kwin.Scripting.loadScript',self.path,self.plugin))
            if sid<0: raise RuntimeError('KWin rejected script')
            self.command('/Scripting/Script'+str(sid),'org.kde.kwin.Script.run')
        except Exception as e:
            print('[Gaming Mode] unavailable:',e,flush=True)
            self.fail()

    def health_check(self):
        if self.mode == 'off':
            self.health_timer = 0
            return False
        if self.bus is None:
            if time.monotonic() >= self.retry_at:
                self.connect()
            return True
        if not self.ready and time.monotonic() - self.started >= 15:
            self.fail("Initial fullscreen report timed out")
            return True
        if self.health_pending:
            return True
        from gi.repository import Gio, GLib
        self.health_pending = True
        generation = self.generation
        def checked(bus, result, *_):
            if generation != self.generation:
                return
            self.health_pending = False
            try:
                loaded = bus.call_finish(result).unpack()[0]
                if not loaded:
                    self.fail("KWin script unloaded")
            except Exception as e:
                self.fail(f"KWin health check failed: {e}")
        try:
            self.bus.call(self.owner, '/Scripting',
                          'org.kde.kwin.Scripting', 'isScriptLoaded',
                          GLib.Variant('(s)', (self.plugin,)),
                          GLib.VariantType.new('(b)'), Gio.DBusCallFlags.NONE,
                          3000, None, checked, None)
        except Exception as e:
            self.fail(f"Unable to request KWin health check: {e}")
        return True

    def fail(self, reason="D-Bus communication failed"):
        print("[Gaming Mode]", reason, "— restoring rendering; retry in 30 seconds", flush=True)
        self.retry_at = time.monotonic() + 30
        self.disconnect()

    def owner_lost(self, *_):
        self.fail()

    def receive(self, connection, sender, path, interface, method, parameters, invocation):
        try:
            if sender != self.owner: raise ValueError('Unexpected sender')
            data=json.loads(parameters.unpack()[0])
            if not isinstance(data,list) or len(data)>128: raise ValueError('Invalid outputs')
            if any(not isinstance(r,list) or len(r)!=4 or any(type(v) not in (int,float) for v in r) or r[2]<=0 or r[3]<=0 for r in data): raise ValueError('Invalid geometry')
            self.rects=data
            if not self.ready:
                print(f"[Gaming Mode] Connected; fullscreen windows: {len(data)}", flush=True)
            self.ready=True
            self.apply()
            invocation.return_value(None)
        except Exception as e:
            invocation.return_dbus_error('org.asciiwall.Gaming.Error',str(e))

    def status(self):
        if self.mode == 'off': return 'Disabled'
        if not self.ready: return 'Reconnecting' if self.bus is None else 'Waiting for KWin report'
        if self.deadlines: return 'Resuming'
        if any(w.gaming_paused or w.gaming_limited for w in self.walls): return 'Active'
        return 'Standby'

    def apply(self):
        if self.timer:
            self.GLib.source_remove(self.timer)
            self.timer = 0
        now = time.monotonic()
        for wall in self.walls:
            affected = self.ready and self.mode != 'off' and bool(self.rects) and (self.mode == 'all' or any(overlaps(wall.geo,r) for r in self.rects))
            if affected:
                self.deadlines.pop(wall, None)
            elif self.ready and self.mode != 'off' and self.delay and (wall.gaming_paused or wall.gaming_limited):
                deadline = self.deadlines.setdefault(wall, now + self.delay)
                if now < deadline:
                    affected = True
                else:
                    self.deadlines.pop(wall, None)
            else:
                self.deadlines.pop(wall, None)
            wall.set_gaming(self.mode in ('monitor','all') and affected, self.mode=='reduce' and affected)
        if self.deadlines:
            self.timer = self.GLib.timeout_add(max(1, int((min(self.deadlines.values())-now)*1000)+1), self.resume)

    def resume(self):
        self.timer = 0
        self.apply()
        return False

    def close(self):
        if self.health_timer:
            self.GLib.source_remove(self.health_timer)
            self.health_timer = 0
        self.disconnect()

    def disconnect(self):
        self.generation += 1
        self.health_pending = False
        self.ready = False
        self.rects = []
        self.deadlines.clear()
        self.apply()
        if self.bus is not None:
            try:
                from gi.repository import Gio, GLib
                if self.owner:
                    self.bus.call(self.owner, '/Scripting', 'org.kde.kwin.Scripting',
                                  'unloadScript', GLib.Variant('(s)', (self.plugin,)),
                                  None, Gio.DBusCallFlags.NONE, 3000, None, None, None)
            except Exception as e:
                print("[Gaming Mode] Script cleanup failed:", e, flush=True)
            if self.reg:
                try: self.bus.unregister_object(self.reg)
                except Exception as e:
                    print("[Gaming Mode] D-Bus cleanup failed:", e, flush=True)
            if self.watch_id:
                from gi.repository import Gio
                Gio.bus_unwatch_name(self.watch_id)
                self.watch_id = 0
        self.bus=None; self.reg=0; self.owner=None; self.ready=False; self.rects=[]
        self.deadlines.clear()
        if self.path:
            try: os.unlink(self.path)
            except OSError: pass
            self.path=None
        self.apply()
