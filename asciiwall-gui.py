#!/usr/bin/env python3
"""GTK3 control panel for asciiwall. Run alongside the wallpaper."""
import argparse
import json
import math
import time
import os
from pathlib import Path
import subprocess
import sys
import signal
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo, GObject
import asciiwall as engine

SCRIPT = Path(__file__).resolve().with_name('asciiwall.py')
PARSER = engine.build_parser()
ACTIONS = {a.dest:a for a in PARSER._actions if a.option_strings}
GROUPS = {
 'Visual': 'effect palette font font_size speed opacity color accent bg',
 'Details': 'charset mark texture quiet bpm density word',
 'Mouse': 'cursor trail_radius pointer',
 'Advanced': 'seed style spacing line_width glow min_level glow_radius scale image color_mode rain_chars shimmer invert',
 'System': 'renderer fps sim_fps monitor_layout monitor aa gl_es no_layer no_patch stats',
}
COLORS = {'color','accent','bg','trail_color'}
NAMES = {'effect':'Effect','palette':'Palette','color':'Primary color','accent':'Accent','bg':'Background','font':'Font','font_size':'Font size','cursor':'Interaction','trail':'Trail enabled','trail_color':'Trail color','trail_radius':'Radius (px)','trail_fade':'Fade (s)','speed':'Speed','pointer':'Mouse capture','renderer':'Renderer','fps':'FPS','sim_fps':'Background FPS','monitor':'Monitor (blank = all)'}

NAMES.update({'charset':'Character set','mark':'Element shape','texture':'ASCII texture','opacity':'Character opacity','quiet':'Clear center area','bpm':'Manual tempo (BPM)','density':'Density','word':'Field effect text','warp':'Terrain warp','seed':'Terrain seed','style':'Contour style','spacing':'Contour spacing','line_width':'Band width','glow':'Glow intensity','min_level':'Minimum ramp level','glow_radius':'Glow radius','scale':'Terrain scale','image':'Image file','color_mode':'Image colors','rain_chars':'Rain characters','shimmer':'Image shimmer','invert':'Invert brightness','aa':'Text antialiasing','gl_es':'Use OpenGL ES','no_layer':'Disable Layer Shell','no_patch':'Disable partial updates','stats':'Log diagnostics to terminal'})
CHOICES={'cursor':{'auto':'Automatic — effect default','trail':'Character trail','fluid':'Fluid distortion','lantern':'Flashlight — local illumination','off':'Off'},'pointer':{'auto':'Automatic (safe)','events':'Local events (KDE Wayland)','hyprland':'Hyprland','x11':'X11','none':'Off'},'renderer':{'auto':'Automatic','gl':'GPU — OpenGL','cpu':'CPU — Cairo'},'mark':{'glyph':'ASCII characters','dot':'Dots'},'texture':{'ramp':'Character ramp','letters':'Scattered letters'},'style':{'bands':'Glowing bands','lines':'Lines'},'aa':{'gray':'Antialiased','none':'Pixelated'},'color_mode':{'accent':'Custom color','full':'Original colors'}}
HELP={'effect':'Choose an animated effect. Switching between CPU and GPU requires restarting the wallpaper.','palette':'Choose a preset. Custom colors below take precedence.','color':'Character color. Blank = use palette.','accent':'Accent color. Blank = use palette.','bg':'Background color. Blank = use palette.','font':'Choose an installed font or enter its name.','font_size':'Character size in pixels. Smaller = more characters.','speed':'1 = normal speed; 0 = stationary.','density':'Number of elements, especially rain and stars.','pointer':'On KDE Wayland, Local events enables interaction but may intercept clicks. Automatic is safer.','cursor':'Choose how the background responds to mouse movement (GPU).','trail_radius':'Mouse influence radius in pixels.','trail_fade':'Fade time in seconds. Higher = longer trail.','trail_color':'Custom trail color; blank = automatic.','fps':'Cursor/trail frame rate limit. 60 is a good starting point.','sim_fps':'CPU background update rate. Blank = automatic.','monitor':'Blank = all monitors; index starts at 0.','bpm':'0 disables tempo; used by Topographic, Ribbon and Zine.','image':'Path to the image used by the Image effect.','opacity':'0 = invisible; 1 = maximum opacity (GPU).','quiet':'0 = no clear area; 1 = clearer center (GPU).','charset':'Character set name or characters in density order. Blank = default.','trail':'Enables the character trail.'}
NAMES['monitor_layout']='Monitor layout'
CHOICES['monitor_layout']={'independent':'Independent','extended':'Extended — GPU','primary':'Primary only'}
HELP['monitor_layout']='Extended: continuous GPU field (except Field); restart required. CPU: use Independent or Primary only.'
HELP['cursor']='Flashlight illuminates the GPU background; CPU effects do not support interaction in this version.'
HELP['stats']='Shows diagnostics in the terminal. The Performance tab works even when this option is off.'
EFFECT_LABELS={'topographic':'Topographic — terrain','ribbon':'Ribbon — flowing ribbons','zine':'Zine — halftone','contour':'Contour — contour lines','rain':'Rain — ASCII rain','wave':'Wave — waves','stars':'Stars — starfield','image':'Image — custom image','aurora':'Aurora — lights','fluid':'Fluid — flow','caustics':'Caustics — reflections','halo':'Halo — rings','ripple':'Ripple — ripples','mesh':'Mesh — grid','field':'Field — text field'}


def effect_label(effect):
 name=EFFECT_LABELS.get(effect,effect.capitalize())
 if effect in engine.GL_ONLY: backend='GPU'
 elif effect in engine.CPU_ONLY: backend='CPU'
 else: backend='CPU/GPU — Auto: CPU'
 return f'[{backend}] {name}'

HELP['effect']='GPU: recommended for smooth animation. CPU: may lag. Contour supports both; Automatic uses CPU. For GPU Contour, select GPU — OpenGL in System. Switching renderers requires a restart.'

SLIDERS = {'font_size':(6,32,1), 'speed':(0,3,.1), 'opacity':(0,1,.05), 'quiet':(0,1,.05), 'density':(0,1,.05), 'trail_radius':(10,250,5), 'trail_fade':(.05,2,.05), 'warp':(0,10,.1)}

def running_engines():
 out={}
 for entry in Path('/proc').iterdir():
  if not entry.name.isdigit(): continue
  try:
   if entry.stat().st_uid != os.getuid(): continue
   argv=(entry/'cmdline').read_bytes().decode(errors='surrogateescape').strip('\0').split('\0')
   if len(argv)<2 or not Path(argv[0]).name.startswith('python'): continue
   if Path(argv[1]).name != SCRIPT.name: continue
   if any(x in argv[2:] for x in ('--set','--list','--doctor','--help','-h')): continue
   if (entry/'stat').read_text().rsplit(')',1)[1].split()[0]=='Z': continue
   out[int(entry.name)]=argv[2:]
  except (OSError,IndexError): continue
 return out

class ChoiceButton(Gtk.Box):
 __gsignals__ = {'changed': (GObject.SignalFlags.RUN_FIRST, None, ())}
 def __init__(self, editable=False):
  super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
  self.options=[]; self.active=None; self.entry=Gtk.Entry() if editable else None
  self.button=Gtk.Button(label='Choose…'); self.button.connect('clicked',self.choose)
  if self.entry is not None: self.pack_start(self.entry,True,True,0)
  self.pack_start(self.button,self.entry is None, self.entry is None,0)
 def append(self,key,label): self.options.append((key,label))
 def get_active_id(self): return self.active
 def set_active_id(self,key):
  for value,label in self.options:
   if value==key:
    changed=self.active!=key; self.active=key
    if self.entry is not None: self.entry.set_text(value)
    else: self.button.set_label(label+'  ▾')
    if changed: self.emit('changed')
    return True
  return False
 def choose(self,*_):
  dialog=Gtk.Dialog(title='Choose an option',transient_for=self.get_toplevel(),modal=True)
  dialog.add_button('Cancel',Gtk.ResponseType.CANCEL)
  dialog.set_default_size(440,360)
  scroll=Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
  listing=Gtk.ListBox(); listing.set_selection_mode(Gtk.SelectionMode.NONE)
  for key,label in self.options:
   row=Gtk.ListBoxRow(); row.choice_key=key
   text=Gtk.Label(label=label,xalign=0); text.set_line_wrap(True); text.set_margin_start(14); text.set_margin_end(14); text.set_margin_top(10); text.set_margin_bottom(10)
   row.add(text); listing.add(row)
  def selected(_list,row):
   self.set_active_id(row.choice_key); dialog.response(Gtk.ResponseType.OK)
  listing.connect('row-activated',selected); listing.set_activate_on_single_click(True)
  scroll.add(listing); dialog.get_content_area().pack_start(scroll,True,True,0)
  dialog.show_all(); dialog.run(); dialog.destroy()

class Panel(Gtk.ApplicationWindow):
 def __init__(self,app):
  super().__init__(application=app,title='Asciiwall Control Center')
  self.set_default_size(920,820)
  self.proc=None; self.widgets={}; self.baseline={}; self.mouse=None; self.last_mouse=0; self.epoch=time.monotonic(); self.swatches={}
  outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10); outer.set_border_width(14); self.add(outer)
  outer.pack_start(Gtk.Label(label='Asciiwall • wallpaper settings',xalign=0),False,False,0)
  outer.pack_start(Gtk.Label(label='1. Choose a look and test it in the preview.  2. Click Apply and save.\n* Requires restarting the wallpaper. Closing this window does not stop the animation.',xalign=0),False,False,0)
  book=Gtk.Notebook(); outer.pack_start(book,True,True,0)
  for group, keys in GROUPS.items():
   scroll=Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
   grid=Gtk.Grid(column_spacing=14,row_spacing=9); grid.set_border_width(12); scroll.add(grid); book.append_page(scroll,Gtk.Label(label=group))
   offset=0
   if group=='Visual':
    self.preview=Gtk.DrawingArea(); self.preview.set_size_request(500,190)
    self.preview.connect('draw',self.draw_preview)
    self.preview.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
    self.preview.connect('motion-notify-event',self.preview_motion)
    grid.attach(Gtk.Label(label='Illustrative animated preview • move the mouse over it',xalign=0),0,0,3,1)
    grid.attach(self.preview,0,1,3,1)
    cards=Gtk.Grid(column_spacing=6,row_spacing=6); cards.set_column_homogeneous(True)
    for n,(name,colors) in enumerate(engine.PALETTES.items()):
     button=Gtk.ToggleButton(); box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
     area=Gtk.DrawingArea(); area.set_size_request(95,48); area.connect('draw',self.draw_swatch,colors)
     box.pack_start(area,True,True,0); box.pack_start(Gtk.Label(label=name),False,False,0); button.add(box)
     button.connect('clicked',self.pick_palette,name); self.swatches[name]=button
     cards.attach(button,n%4,n//4,1,1)
    grid.attach(cards,0,2,3,1); offset=3
   if group=='Mouse':
    notice=Gtk.Label(label='In development: Trail, Fluid and Automatic. Temporarily unavailable while we improve visual quality.',xalign=0); notice.set_line_wrap(True); grid.attach(notice,0,0,3,1); offset=1
   for i,key in enumerate(keys.split(),offset):
    a=ACTIONS[key]; label=Gtk.Label(label=NAMES.get(key,key.replace('_',' '))+(' *' if key in engine.LIVE_IMMUTABLE else ''),xalign=0)
    label.set_line_wrap(True); label.set_max_width_chars(25); grid.attach(label,0,i,1,1)
    if key=='font':
     w=ChoiceButton(editable=True)
     preferred=['monospace','JetBrains Mono','IBM Plex Mono','Fira Code','Source Code Pro','Cascadia Mono','Hack','Iosevka','DejaVu Sans Mono','Liberation Mono','Noto Sans Mono','Ubuntu Mono']
     installed={f.get_name() for f in self.get_pango_context().list_families() if f.is_monospace()}
     for name in ['monospace']+[f for f in preferred[1:] if f in installed]+sorted(installed-set(preferred),key=str.casefold): w.append(name,name)
     w.entry.set_placeholder_text('Installed or custom font')
    elif a.choices:
     w=ChoiceButton(); [w.append(str(v), (effect_label(v) if key=='effect' else CHOICES.get(key,{}).get(v,str(v)))) for v in a.choices if key!='cursor' or v in ('lantern','off')]
    elif key in SLIDERS:
     lo,hi,step=SLIDERS[key]; w=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,lo,hi,step); w.set_digits(2 if step<.1 else 1); w.set_value_pos(Gtk.PositionType.RIGHT)
    elif isinstance(a.default,bool): w=Gtk.CheckButton(label='Enabled')
    else: w=Gtk.Entry(); w.set_placeholder_text('Default' if a.default is None else str(a.default))
    w.set_hexpand(True); help_text=HELP.get(key,a.help or NAMES.get(key,key)); w.set_tooltip_text(help_text); label.set_tooltip_text(help_text)
    field=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3); field.pack_start(w,False,False,0)
    hint=Gtk.Label(label=help_text,xalign=0); hint.set_line_wrap(True); hint.set_max_width_chars(62); hint.get_style_context().add_class('dim-label'); field.pack_start(hint,False,False,0)
    grid.attach(field,1,i,1,1); self.widgets[key]=w
    if key in COLORS:
     b=Gtk.ColorButton(); b.connect('color-set',lambda b,w=w: w.set_text('#%02x%02x%02x'%tuple(round(x*255) for x in (b.get_rgba().red,b.get_rgba().green,b.get_rgba().blue)))); grid.attach(b,2,i,1,1)
  perf=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14); perf.set_border_width(20)
  perf.pack_start(Gtk.Label(label='Real-time wallpaper performance',xalign=0),False,False,0)
  self.perf_labels={}; self.cpu_previous=None
  for key,title in [('state','Engine status'),('renderer','Renderer'),('screens','Monitors reporting data'),('fps','FPS per monitor'),('ms','Draw time per frame'),('cpu','Engine CPU (100% = one core)'),('ram','Resident memory (RAM)')]:
   line=Gtk.Box(spacing=12); line.pack_start(Gtk.Label(label=title,xalign=0),True,True,0)
   value=Gtk.Label(label='—',xalign=1); line.pack_end(value,False,False,0); self.perf_labels[key]=value; perf.pack_start(line,False,False,0)
  hint=Gtk.Label(label='Updated every second. FPS measures drawn frames, not frames presented by the compositor. GPU draw time measures CPU submission work, not actual GPU execution time. CPU and RAM exclude the GUI.',xalign=0); hint.set_line_wrap(True); perf.pack_start(hint,False,False,0)
  book.append_page(perf,Gtk.Label(label='Performance'))
  GLib.timeout_add(1000,self.update_performance)
  row=Gtk.Box(spacing=6); outer.pack_start(row,False,False,0)
  for label,cb in [('Apply and save',self.apply),('Reload',self.reload),('Restore defaults',self.confirm_reset),('Start / restart',self.start),('Stop',self.stop)]:
   b=Gtk.Button(label=label); b.connect('clicked',cb); row.pack_start(b,True,True,0)
   if cb==self.apply: b.get_style_context().add_class('suggested-action')
  self.status=Gtk.Label(xalign=0); self.status.set_line_wrap(True); outer.pack_start(self.status,False,False,0)
  self.reload(); self.show_all()
  self.widgets['palette'].connect('changed',self.sync_palette)
  self.sync_palette(); GLib.timeout_add(100,self.tick)
 def update_performance(self):
  values={k:'—' for k in self.perf_labels}; engines=running_engines()
  values['state']='Running' if engines else 'Stopped'
  if engines:
   pid=next(iter(engines)); now=time.monotonic()
   try:
    stat=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()
    ticks=int(stat[11])+int(stat[12]); previous=self.cpu_previous
    if previous and previous[0]==pid and now>previous[1]: values['cpu']=f'{100*(ticks-previous[2])/os.sysconf("SC_CLK_TCK")/(now-previous[1]):.1f}%'
    self.cpu_previous=(pid,now,ticks)
    values['ram']=f'{int(stat[21])*os.sysconf("SC_PAGE_SIZE")/1048576:.1f} MiB'
   except (OSError,ValueError,IndexError): self.cpu_previous=None
   try:
    data=json.loads(Path(engine.live_conf_path()).with_name('performance.json').read_text())
    if data['pid']==pid and 0<=now-data['timestamp']<4:
     monitors=[m for m in data['monitors'] if 0<=now-m['timestamp']<4]
     if monitors:
      values['renderer']=monitors[0]['renderer']; values['screens']=str(len(monitors))
      values['fps']=' / '.join(f"{m['fps']:.1f}" for m in monitors)
      values['ms']=' / '.join(f"{m['ms']:.2f} ms" for m in monitors)
   except (OSError,ValueError,KeyError,TypeError): pass
  else: self.cpu_previous=None
  for key,value in values.items(): self.perf_labels[key].set_text(value)
  return True
 def pick_palette(self,button,name):
  if getattr(self,'syncing',False): return
  self.widgets['palette'].set_active_id(name); self.sync_palette()
 def sync_palette(self,*_):
  name=self.widgets['palette'].get_active_id()
  self.syncing=True
  try:
   for key,b in self.swatches.items(): b.set_active(key==name)
  finally: self.syncing=False
 def tick(self):
  if self.preview.get_mapped() and self.is_active(): self.preview.queue_draw()
  return True
 def preview_motion(self,w,event):
  self.mouse=(event.x,event.y); self.last_mouse=time.monotonic(); return False
 def draw_swatch(self,w,cr,colors):
  return self.paint(w,cr,colors,'topographic',0,8,1,False)
 def draw_preview(self,w,cr):
  v=self.values(); colors=list(engine.PALETTES.get(v['palette'],engine.PALETTES['ocean']))
  for i,k in enumerate(('color','accent','bg')):
   if v[k]:
    try: engine.parse_color(v[k]); colors[i]=v[k]
    except ValueError: pass
  return self.paint(w,cr,colors,v['effect'],(time.monotonic()-self.epoch)*float(v['speed']),float(v['font_size']),float(v['opacity']),True)
 def paint(self,w,cr,colors,effect,t,size,opacity,interactive):
  width=w.get_allocated_width(); height=w.get_allocated_height(); ink,accent,bg=map(engine.parse_color,colors)
  cr.set_source_rgb(*bg); cr.paint(); cr.select_font_face('monospace'); cr.set_font_size(size)
  dx=max(4,size*.65); dy=max(6,size*1.05); v=self.values() if interactive else {}; mode=v.get('cursor','off')
  if interactive:
   layout=PangoCairo.create_layout(cr); desc=Pango.FontDescription(); desc.set_family(v.get('font') or 'monospace'); desc.set_absolute_size(size*Pango.SCALE); layout.set_font_description(desc)
   layout.set_text('M',-1); tw,th=layout.get_pixel_size(); dx=max(1,tw); dy=max(1,th)
  for j in range(int(height/dy)):
   for i in range(int(width/dx)):
    px=i*dx; py=j*dy; x=px/max(width,1)*12; y=py/max(height,1)*6; m=0
    if interactive and self.mouse and mode!='off':
     r=max(1,float(v['trail_radius'])); d=math.hypot(px-self.mouse[0],py-self.mouse[1]); m=math.exp(-2*(d/r)**2)*math.exp(-(time.monotonic()-self.last_mouse)/max(.05,0.4))
     if mode=='fluid': x+=.3*m*math.sin(d*.12); y+=.3*m*math.cos(d*.12)
    z=math.sin(x*.8+math.sin(y+t*.3)*1.5)+math.cos(y*1.3+x*.35-t*.2)
    if effect=='ribbon': z=math.sin(y*2+2*math.sin(x*.6+t*.3))
    elif effect=='zine': z=math.sin(x*5+y*5+t*.4)*math.cos(x*2-y*3)
    elif effect in ('mesh','field','interference'): z=math.sin(x*2+t)*math.cos(y*2-t*.4)
    elif effect in ('ripple','halo','shockwave'): z=math.sin(math.hypot(x-6,y-3)*4-t)
    elif effect in ('rain','cascade','stars','constellation'): z=math.sin(i*12.9898+j*78.233+t*.5)
    a=abs(math.sin(z*3.4))**5 if effect in ('topographic','contour') else abs(z)/2
    if mode in ('trail','lantern','auto'): a=min(1,a+m*.7)
    if a<.08: continue
    c=accent if a>.82 else ink; cr.set_source_rgba(*c,min(1,a)*opacity); 
    glyph='.:+*#@'[min(5,int(a*6))]
    if interactive:
     cr.move_to(px,py); layout.set_text(glyph,-1); PangoCairo.show_layout(cr,layout)
    else:
     cr.move_to(px,py+size); cr.show_text(glyph)
  return False
 def values(self):
  return {k: (w.entry.get_text() if k=='font' else w.get_active_id() if isinstance(w,ChoiceButton) else ('on' if w.get_active() else 'off') if isinstance(w,Gtk.CheckButton) else str(w.get_value()) if isinstance(w,Gtk.Scale) else w.get_text()) for k,w in self.widgets.items()}
 def reload(self,*_):
  try: args=PARSER.parse_args(next(iter(running_engines().values()),[])+engine.pairs_to_tokens(engine.read_live_pairs()))
  except (ValueError,SystemExit,argparse.ArgumentError) as e: self.status.set_text('Invalid configuration: '+str(e)); return
  for k,w in self.widgets.items():
   v=getattr(args,k)
   if k=='cursor' and v not in ('lantern','off'): v='lantern'
   if k=='font': w.entry.set_text(str(v or 'monospace'))
   elif isinstance(w,ChoiceButton): w.set_active_id(str(v))
   elif isinstance(w,Gtk.CheckButton): w.set_active(bool(v))
   elif isinstance(w,Gtk.Scale): w.set_value(float(v))
   else: w.set_text('' if v is None else str(v))
  self.baseline=self.values(); self.status.set_text('Wallpaper is running.' if running_engines() else 'Wallpaper is stopped. Click Start.')
 def call(self,args):
  p=subprocess.run([sys.executable,str(SCRIPT),*args],capture_output=True,text=True)
  self.status.set_text((p.stdout+'\n'+p.stderr).strip()); return p.returncode==0
 def apply(self,*_):
  vals=self.values(); changed=[k for k,v in vals.items() if v!=self.baseline.get(k) and k not in engine.LIVE_IMMUTABLE]
  if not changed: self.status.set_text('No live changes. Options marked * apply at startup.'); return True
  # Empty optional text is accepted by engine for color/charset; image may be required.
  ok=self.call(['--set',*[k.replace('_','-')+'='+vals[k] for k in changed]])
  if ok:
   for k in changed:self.baseline[k]=vals[k]
   self.status.set_text(self.status.get_text()+'\nSwitching between CPU and GPU requires a restart.')
  return ok
 def confirm_reset(self,*_):
  dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text='Restore default settings?')
  dialog.format_secondary_text('Saved customizations will be removed.'); response=dialog.run(); dialog.destroy()
  if response==Gtk.ResponseType.OK: self.reset()
 def reset(self,*_):
  if self.call(['--set','reset']): self.reload()
 def stop(self,*_):
  for pid in running_engines():
   try: os.kill(pid,signal.SIGTERM)
   except ProcessLookupError: pass
  deadline=time.monotonic()+3
  while running_engines() and time.monotonic()<deadline: time.sleep(.05)
  ok=not running_engines()
  self.status.set_text('Wallpaper stopped.' if ok else 'Wallpaper is still stopping. Try again.')
  return ok
 def start(self,*_):
  vals=self.values(); pairs=[(k.replace('_','-'),v) for k,v in vals.items() if k in engine.LIVE_IMMUTABLE and v!='']
  try:
   tokens=engine.pairs_to_tokens(pairs)
   # Validate full effective settings before launching.
   engine.finalize_args(PARSER.parse_args(tokens+engine.pairs_to_tokens([(k.replace('_','-'),v) for k,v in vals.items() if k not in engine.LIVE_IMMUTABLE and v!=''])))
  except (ValueError,SystemExit,argparse.ArgumentError) as e: self.status.set_text('Invalid configuration: '+str(e)); return
  if not self.apply(): return
  if not self.stop(): return
  tokens=engine.pairs_to_tokens([(k.replace('_','-'),v) for k,v in vals.items() if v!=''])
  self.proc=subprocess.Popen([sys.executable,str(SCRIPT),*tokens],start_new_session=True); self.status.set_text('Wallpaper started.')
  GLib.timeout_add(1200,self.check_process,self.proc)
 def check_process(self,p):
  if p.poll() is not None:self.status.set_text('Wallpaper exited with code '+str(p.returncode)+'. Check the control panel terminal.')
  return False

if __name__=='__main__':
 app=Gtk.Application(application_id="org.asciiwall.ControlCenter")
 def activate(app):
  win=app.get_active_window()
  if win is None: win=Panel(app)
  win.present()
 app.connect("activate",activate)
 app.run(sys.argv)
