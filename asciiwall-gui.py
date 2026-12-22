#!/usr/bin/env python3
"""GTK3 control panel for asciiwall. Run alongside the wallpaper."""
import argparse
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import ClassVar

import gi

gi.require_version('Gtk','3.0')
gi.require_version('Gdk','3.0')
import threading
import webbrowser

from gi.repository import Gdk, GLib, GObject, Gtk, Pango

import asciiwall as engine
import asciiwall_autostart as autostart
import asciiwall_updates as updates

SCRIPT = Path(__file__).resolve().with_name('asciiwall.py')
PARSER = engine.build_parser()
ACTIONS = {a.dest:a for a in PARSER._actions if a.option_strings}
GROUPS = {
 'Appearance': 'effect sandstorm_scale sandstorm_wind sandstorm_storm sandstorm_density storage_mode storage_path storage_interval finish charset font finish_intensity font_size speed opacity | mark texture quiet bpm density word finish_mix mix_amount seed style spacing line_width glow min_level glow_radius scale image color_mode rain_chars shimmer invert',
 'Colors': 'gradient palette color accent bg',
 'Interaction': 'cursor trail_radius trail_fade sandworm_intensity sandworm_dispersion gravity_strength gravity_horizon gravity_ring gravity_smoothness | pointer',
 'Settings': 'renderer monitor_layout fps monitor | sim_fps aa gl_es no_layer no_patch stats',
}
COLORS = {'color','accent','bg','trail_color'}
NAMES = {'effect':'Effect','palette':'Palette','color':'Primary color','accent':'Accent','bg':'Background','font':'Font','font_size':'Font size','cursor':'Interaction','trail':'Trail enabled','trail_color':'Trail color','trail_radius':'Radius (px)','trail_fade':'Fade (s)','speed':'Speed','pointer':'Mouse capture','renderer':'Renderer','fps':'FPS','sim_fps':'Background FPS','monitor':'Monitor (blank = all)'}

NAMES.update({"storage_mode":"Connection density source","storage_path":"Mount path","storage_interval":"Storage refresh (s)",'charset':'Character set','mark':'Element shape','texture':'ASCII texture','opacity':'Opacity','quiet':'Clear center area','bpm':'Manual tempo (BPM)','density':'Density','word':'Field effect text','warp':'Terrain warp','seed':'Terrain seed','style':'Contour style','spacing':'Contour spacing','line_width':'Band width','glow':'Glow intensity','min_level':'Minimum ramp level','glow_radius':'Glow radius','scale':'Terrain scale','image':'Image file','color_mode':'Image colors','rain_chars':'Rain characters','shimmer':'Image shimmer','invert':'Invert brightness','aa':'Text antialiasing','gl_es':'Use OpenGL ES','no_layer':'Disable Layer Shell','no_patch':'Disable partial updates','stats':'Log diagnostics to terminal'})
CHOICES={'cursor':{'auto':'Automatic — effect default','trail':'Character trail','fluid':'Fluid distortion','lantern':'Lantern','off':'Off'},'pointer':{'auto':'Automatic (safe)','events':'Local events (KDE Wayland)','hyprland':'Hyprland','x11':'X11','none':'Off'},'renderer':{'auto':'Automatic','gl':'GPU — OpenGL','cpu':'CPU — Cairo'},'mark':{'glyph':'ASCII characters','dot':'Dots'},'texture':{'ramp':'Character ramp','letters':'Scattered letters'},'style':{'bands':'Glowing bands','lines':'Lines'},'aa':{'gray':'Antialiased','none':'Pixelated'},'color_mode':{'accent':'Custom color','full':'Original colors'}}
HELP={
    'effect':'Choose an animated effect. Switching between CPU and GPU requires restarting the wallpaper.',
    'palette':'Choose a preset. Custom colors below take precedence.',
    'color':'Character color. Blank = use palette.',
    'accent':'Accent color. Blank = use palette.',
    'bg':'Background color. Blank = use palette.',
    'font':'Choose an installed font or enter its name.',
    'font_size':'Character size in pixels. Smaller = more characters.',
    'speed':'1 = normal speed; 0 = stationary.',
    'density':'Number of elements, especially rain and stars.',
    'pointer':'On KDE Wayland, Local events enables interaction but may intercept clicks. Automatic is safer.',
    'cursor':'Choose how the background responds to mouse movement (GPU).',
    'trail_radius':'Mouse influence radius in pixels.',
    'trail_fade':'Fade time in seconds. Higher = longer trail.',
    'trail_color':'Custom trail color; blank = automatic.',
    'fps':'Cursor/trail frame rate limit. 60 is a good starting point.',
    'sim_fps':'CPU background update rate. Blank = automatic.',
    'monitor':'Blank = all monitors; index starts at 0.',
    'bpm':'0 disables tempo; used by Topographic and Ribbon.',
    'image':'Path to the image used by the Image effect.',
    'opacity':'0 = invisible; 1 = maximum opacity (GPU).',
    'quiet':'0 = no clear area; 1 = clearer center (GPU).',
    'charset':'Character set name or characters in density order. Blank = default.',
    'trail':'Enables the character trail.',
}
NAMES.update({'finish':'Finish (GPU)','gradient':'Gradient palette (GPU)'})
HELP.update({"storage_mode":"Static or storage-reactive connections. Combined uses mounted local filesystems.","storage_path":"Mount point of the selected filesystem, e.g. /mnt/data.","storage_interval":"Seconds between storage queries.",'finish':'Independent GPU drawing style. Legacy preserves the existing shape setting. CPU effects ignore this option.','gradient':'Multicolor GPU palette. Overrides primary and accent colors; custom background still applies. Off restores the standard palette.'})
NAMES['monitor_layout']='Monitor layout'
CHOICES['monitor_layout']={'independent':'Independent','extended':'Extended — GPU','primary':'Primary only'}
HELP['monitor_layout']='Extended: continuous GPU field (except Field); restart required. CPU: use Independent or Primary only.'
HELP['cursor']='Lantern illuminates the field; Wake leaves a persistent distortion along the cursor path. GPU only.'
CHOICES['cursor']['wake']='Wake'
CHOICES['cursor']['sandworm']='Sandworm'
NAMES.update({'finish_intensity':'Finish intensity','finish_mix':'Dither overlay','mix_amount':'Overlay intensity'})
HELP.update({'finish_intensity':'Blend the selected finish with the smooth field. Legacy is unchanged.','finish_mix':'Optional Bayer or Blue Noise overlay.','mix_amount':'Blend strength of the optional overlay.'})
HELP['stats']='Shows diagnostics in the terminal. The Performance tab works even when this option is off.'
EFFECT_LABELS={'sandstorm':'Sandstorm — desert dunes','topographic':'Topographic — terrain','ribbon':'Ribbon — flowing ribbons','contour':'Contour — contour lines','rain':'Rain — ASCII rain','wave':'Wave — waves','stars':'Stars — starfield','image':'Image — custom image','aurora':'Aurora — lights','fluid':'Fluid — flow','caustics':'Caustics — reflections','halo':'Halo — rings','ripple':'Ripple — ripples','mesh':'Mesh — grid','field':'Field — text field','constellation':'Constellation — connected stars'}


def effect_label(effect):
 name=EFFECT_LABELS.get(effect,effect.capitalize())
 if effect in engine.GL_ONLY: backend='GPU'
 elif effect in engine.CPU_ONLY: backend='CPU'
 else: backend='CPU/GPU — Auto: CPU'
 return f'[{backend}] {name}'

HELP['effect']='GPU: recommended for smooth animation. CPU: may lag. Contour supports both; Automatic uses CPU. For GPU Contour, select GPU — OpenGL in Settings. Switching renderers requires a restart.'

HELP.update({
    'mark': 'Choose ASCII glyphs or halftone dots in the Legacy GPU finish.',
    'texture': 'Use a density-ordered character ramp or scattered letters lit by field intensity.',
    'word': 'Text repeated in the GPU Field effect.',
    'seed': 'Changes the generated terrain pattern without changing its scale.',
    'style': 'Choose glowing contour bands or thin contour lines.',
    'spacing': 'Average distance between contours, measured in character cells.',
    'line_width': 'Half-width of contour bands in character cells.',
    'glow': 'Strength of the background glow in contour bands; zero disables it.',
    'min_level': 'Lowest character ramp level drawn in contour bands. Lower values include faint dots and may cost more CPU time.',
    'glow_radius': 'Spread of contour-band glow in character cells.',
    'scale': 'Terrain feature size; higher values produce larger features.',
    'color_mode': 'Use a custom character color or the original source image colors.',
    'rain_chars': 'Custom characters used by Rain; leave blank for the default set.',
    'shimmer': 'Amount of animated brightness variation in Image; zero keeps it static.',
    'invert': 'Reverse source image luminance, exchanging light and dark areas.',
    'renderer': 'Automatic selects the effect default. GPU uses OpenGL; CPU uses Cairo. Restart to change.',
    'aa': 'Smooth glyph edges with gray antialiasing or use sharp pixelated edges.',
    'gl_es': 'Request OpenGL ES instead of desktop OpenGL. Restart required.',
    'no_layer': 'Disable Wayland Layer Shell and use a regular desktop window fallback. Restart required.',
    'no_patch': 'Disable differential CPU drawing updates if rendering artifacts occur. May increase drawing work.',
    'fps': 'Maximum drawing frame rate; actual FPS depends on rendering and display timing.',
    'sim_fps': 'CPU background simulation update rate; blank uses the effect default.',
    'cursor': 'Choose Lantern, Wake, Gravity, Sandworm or Off. GPU only.',
    'storage_mode': 'Static uses fixed connection density; Combined uses local mounted filesystems, System uses root, and Selected uses a chosen mount.',
    'storage_interval': 'How often filesystem usage is sampled, in seconds; shorter intervals update more frequently.',
})

SLIDERS = {'finish_intensity':(0,1,.05), 'mix_amount':(0,1,.05), 'font_size':(6,32,1), 'speed':(0,3,.1), 'opacity':(0,1,.05), 'quiet':(0,1,.05), 'density':(0,1,.05), 'trail_radius':(10,250,5), 'trail_fade':(.05,2,.05), 'warp':(0,10,.1)}
NAMES.update({'gravity_strength':'Gravity Strength','gravity_horizon':'Core Compression','gravity_ring':'Ring Intensity','gravity_smoothness':'Smoothness (s)'})
HELP.update({'gravity_strength':'Controls how strongly the ASCII field bends around the cursor.','gravity_horizon':'Controls the strength and extent of the central ASCII compression.','gravity_ring':'Brightness of the ring around the compressed core.','gravity_smoothness':'Time constant for cursor following; zero follows instantly.'})
SLIDERS.update({'gravity_strength':(0,2,.05),'gravity_horizon':(.05,.5,.01),'gravity_ring':(0,1,.05),'gravity_smoothness':(0,.3,.01)})
NAMES.update({'sandworm_intensity':'Sand Intensity','sandworm_dispersion':'Sand Dispersion'})
HELP.update({'sandworm_intensity':'Amount of windblown sand. 0 disables airborne grains; 1 preserves the original Sandworm V3.','sandworm_dispersion':'Controls lateral spread and wind drift of the airborne sand. Lower values keep grains near the trail. 1 is the original V3.'})
SLIDERS.update({'sandworm_intensity':(0,2,.05),'sandworm_dispersion':(.25,2,.05)})


NAMES.update({'sandstorm_scale': 'Dune scale', 'sandstorm_wind': 'Wind speed', 'sandstorm_storm': 'Storm intensity', 'sandstorm_density': 'Sand density'})
HELP.update({'sandstorm_scale': 'Higher values produce larger dunes.', 'sandstorm_wind': 'Speed of airborne sand, independent of terrain motion.', 'sandstorm_storm': 'Strength of atmospheric dust and gusts.', 'sandstorm_density': 'Amount of visible airborne sand.'})
SLIDERS.update({'sandstorm_scale': (0.5, 3.0, 0.05), 'sandstorm_wind': (0.0, 3.0, 0.05), 'sandstorm_storm': (0.0, 2.0, 0.05), 'sandstorm_density': (0.0, 2.0, 0.05)})


def small_hint(message):
 hint=Gtk.Label(label=message,xalign=0); hint.set_line_wrap(True); hint.set_max_width_chars(62)
 hint.get_style_context().add_class('dim-label'); attrs=Pango.AttrList(); attrs.insert(Pango.attr_scale_new(.85)); hint.set_attributes(attrs)
 return hint


def running_engines():
 out={}
 for entry in Path('/proc').iterdir():
  if not entry.name.isdigit(): continue
  try:
   if entry.stat().st_uid != os.getuid(): continue
   argv=(entry/'cmdline').read_bytes().decode(errors='surrogateescape').strip('\0').split('\0')
   if len(argv)<2 or not Path(argv[0]).name.startswith('python'): continue
   script_path=Path(argv[1])
   if not script_path.is_absolute(): script_path=(entry/'cwd').resolve()/script_path
   if script_path.resolve()!=SCRIPT: continue
   if any(x in argv[2:] for x in ('--set','--list','--doctor','--help','-h')): continue
   if (entry/'stat').read_text().rsplit(')',1)[1].split()[0]=='Z': continue
   out[int(entry.name)]=argv[2:]
  except (OSError,IndexError): continue
 return out

class ChoiceButton(Gtk.Box):
 __gsignals__: ClassVar = {'changed': (GObject.SignalFlags.RUN_FIRST, None, ())}
 def __init__(self, editable=False, font_preview=False, display_labels=False):
  super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
  self.display_labels=display_labels; self.font_preview=font_preview; self.unavailable=set(); self.options=[]; self.previews={}; self.categories={}; self.active=None; self.entry=Gtk.Entry() if editable else None
  self.button=Gtk.Button(label='Choose…'); self.button.connect('clicked',self.choose)
  if self.entry is not None: self.pack_start(self.entry,True,True,0)
  self.pack_start(self.button,self.entry is None, self.entry is None,0)
 def append(self,key,label): self.options.append((key,label))
 def get_active_id(self): return self.active
 def set_active_id(self,key):
  if key in self.unavailable: return False
  for value,label in self.options:
   if value==key:
    changed=self.active!=key; self.active=key
    if self.entry is not None: self.entry.set_text(label if self.display_labels else value)
    else: self.button.set_label(label+'  ▾')
    if changed: self.emit('changed')
    return True
  return False
 def entry_value(self):
  text=self.entry.get_text()
  if self.display_labels:
   for key,label in self.options:
    if text==label or text==key: return key
  return text
 def choose(self,*_):
  dialog=Gtk.Dialog(title='Choose a font' if self.font_preview else 'Choose an option',transient_for=self.get_toplevel(),modal=True)
  dialog.add_button('Cancel',Gtk.ResponseType.CANCEL)
  dialog.set_default_size(440,360)
  scroll=Gtk.ScrolledWindow(); scroll.set_overlay_scrolling(False); scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
  listing=Gtk.ListBox(); listing.set_selection_mode(Gtk.SelectionMode.NONE)
  previous=None
  for key,label in self.options:
   category=self.categories.get(key)
   if category and category!=previous:
    heading=Gtk.ListBoxRow(); heading.set_activatable(False); heading.set_selectable(False)
    caption=Gtk.Label(label=category,xalign=0); caption.get_style_context().add_class('dim-label'); caption.set_margin_start(14); caption.set_margin_top(12); heading.add(caption); listing.add(heading)
   previous=category
   row=Gtk.ListBoxRow(); row.choice_key=key
   text=Gtk.Label(label=label,xalign=0); text.set_line_wrap(True); text.set_margin_start(14); text.set_margin_end(14); text.set_margin_top(10); text.set_margin_bottom(10)
   if key in self.unavailable:
    row.set_activatable(False); row.set_selectable(False); text.set_text(label+" — Not installed"); text.set_sensitive(False)
    row.set_tooltip_text("Run bash install.sh --fonts-only to install recommended fonts.")
   elif self.font_preview:
    desc=Pango.FontDescription(); desc.set_family(key); desc.set_size(12*Pango.SCALE)
    attrs=Pango.AttrList(); attrs.insert(Pango.attr_font_desc_new(desc)); text.set_attributes(attrs)
   content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2); content.pack_start(text,False,False,0)
   if key in self.previews:
    preview=Gtk.Label(label=self.previews[key],xalign=0); preview.set_line_wrap(True); preview.set_margin_start(14); preview.set_margin_end(14); preview.override_font(Pango.FontDescription('monospace 12')); content.pack_start(preview,False,False,0)
   row.add(content); listing.add(row)
  def selected(_list,row):
   if not hasattr(row,'choice_key') or row.choice_key in self.unavailable: return
   self.set_active_id(row.choice_key); dialog.response(Gtk.ResponseType.OK)
  listing.connect('row-activated',selected); listing.set_activate_on_single_click(True)
  scroll.add(listing); dialog.get_content_area().pack_start(scroll,True,True,0)
  dialog.show_all(); dialog.run(); dialog.destroy()

class Panel(Gtk.ApplicationWindow):
 def __init__(self,app):
  super().__init__(application=app,title='AsciiWall Control Center '+updates.VERSION)
  self.set_icon_from_file(str(updates.ROOT/'assets'/'asciiwall.png'))
  self.update_prefs=updates.preferences(); self.update_busy=False
  self.set_default_size(800,650)
  self.get_style_context().add_class('asciiwall-control-center')
  self.scroll_css=Gtk.CssProvider()
  self.scroll_css.load_from_data(b"""
.asciiwall-control-center scrollbar.vertical,
.asciiwall-control-center scrollbar.vertical trough {
 background: transparent; border: none; box-shadow: none;
 min-width: 10px; padding: 0; margin: 0;
}
.asciiwall-control-center scrollbar.vertical slider {
 background-color: alpha(@theme_fg_color, 0.30);
 background-image: none; border: none; box-shadow: none;
 border-radius: 8px; min-width: 3px; min-height: 28px;
 margin: 0 3px 0 4px;
 transition: margin 140ms ease, background-color 140ms ease;
}
.asciiwall-control-center scrollbar.vertical:hover slider,
.asciiwall-control-center scrollbar.vertical slider:active {
 background-color: alpha(@theme_fg_color, 0.60);
 margin: 0 1px 0 1px;
}
.asciiwall-control-center scrollbar.vertical button {
 min-width: 0; min-height: 0; padding: 0; margin: 0;
 border: none; background: transparent;
}
""")
  Gtk.StyleContext.add_provider_for_screen(self.get_screen(),self.scroll_css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

  self.proc=None; self.widgets={}; self.baseline={}; self.swatches={}; self.gradient_swatches={}; self.labels={}; self.hints={}; self.color_buttons={}; self.fields={}; self.color_pages={}
  outer=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10); outer.set_margin_start(14); outer.set_margin_end(14); outer.set_margin_top(14); outer.set_margin_bottom(14); self.add(outer)
  outer.pack_start(Gtk.Label(label='Choose a look and apply. * Requires restart.',xalign=0),False,False,0)
  body=Gtk.Box(spacing=12); outer.pack_start(body,True,True,0)
  sidebar=Gtk.ListBox(); sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE); sidebar.set_activate_on_single_click(True)
  sidebar.set_size_request(142,-1); sidebar.get_style_context().add_class('navigation-sidebar')
  body.pack_start(sidebar,False,False,0)
  book=Gtk.Stack(); book.set_transition_type(Gtk.StackTransitionType.NONE); book.set_hhomogeneous(False); book.set_vhomogeneous(False)
  scroll_css=Gtk.CssProvider()
  scroll_css.load_from_data(b"scrollbar.vertical, scrollbar.vertical trough { border: none; box-shadow: none; background-image: none; background-color: transparent; }")
  Gtk.StyleContext.add_provider_for_screen(self.get_screen(),scroll_css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+1)
  frame=Gtk.Frame(); frame.set_shadow_type(Gtk.ShadowType.IN); frame.add(book)
  book.set_margin_start(10); book.set_margin_end(10); book.set_margin_top(8); book.set_margin_bottom(8)
  body.pack_start(frame,True,True,0)
  def add_page(page,name):
   if isinstance(page,Gtk.ScrolledWindow): page.set_overlay_scrolling(False)
   content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
   heading=Gtk.Label(label=name,xalign=0); attrs=Pango.AttrList(); attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD)); attrs.insert(Pango.attr_scale_new(1.2)); heading.set_attributes(attrs)
   content.pack_start(heading,False,False,0); content.pack_start(page,True,True,0)
   book.add_named(content,name)
   item=Gtk.ListBoxRow(); item.page_name=name
   line=Gtk.Box(spacing=8); line.set_border_width(8)
   line.pack_start(Gtk.Label(label=name,xalign=0),True,True,0); item.add(line); sidebar.add(item)
  sidebar.connect('row-selected',lambda _list,item: book.set_visible_child_name(item.page_name) if item is not None else None)
  for group, keys in GROUPS.items():
   scroll=Gtk.ScrolledWindow(); scroll.set_overlay_scrolling(False); scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC); scroll.set_min_content_height(180)
   grid=Gtk.Grid(column_spacing=14,row_spacing=7); grid.set_border_width(10); scroll.add(grid); add_page(scroll,group)
   offset=0
   if group=='Interaction':
    self.interaction_hint=small_hint(
     'Mouse interaction effects require the GPU renderer. '
     'Select a GPU-compatible effect in Appearance and '
     'GPU — OpenGL or Automatic in Settings.'
    )
    self.interaction_hint.set_no_show_all(True)
    grid.attach(self.interaction_hint,0,0,3,1)
    offset=1
   if group=='Settings':
    self.autostart_toggle=Gtk.CheckButton(label='Start automatically on login')
    self.autostart_toggle.set_tooltip_text('Launch the wallpaper after login. Changes take effect immediately.')
    auto_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3); auto_box.pack_start(self.autostart_toggle,False,False,0)
    auto_box.pack_start(small_hint('Launch the wallpaper after login. Changes take effect immediately.'),False,False,0)
    grid.attach(auto_box,0,0,3,1); offset=1
   if group=='Colors':
    colorbook=Gtk.Notebook(); grid.attach(colorbook,0,0,3,1); self.colorbook=colorbook
    cards=Gtk.Grid(column_spacing=6,row_spacing=6); cards.set_column_homogeneous(True)
    for n,(name,colors) in enumerate(engine.PALETTES.items()):
     button=Gtk.ToggleButton(); box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
     area=Gtk.DrawingArea(); area.set_size_request(80,36); area.connect('draw',self.draw_swatch,colors)
     box.pack_start(area,True,True,0); box.pack_start(Gtk.Label(label=name.title()),False,False,0); button.add(box)
     button.connect('clicked',self.pick_palette,name); self.swatches[name]=button
     cards.attach(button,n%3,n//3,1,1)
    standard_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6); standard_box.pack_start(small_hint('Choose a preset for background, character and accent colors. Custom colors override the preset.'),False,False,0); standard_box.pack_start(cards,False,False,0)
    standard_box.pack_start(Gtk.Separator(),False,False,4)
    standard_box.pack_start(Gtk.Label(label='Custom Presets',xalign=0),False,False,0)
    self.home_preset_hint=small_hint('Create named presets in the Custom tab.')
    standard_box.pack_start(self.home_preset_hint,False,False,0)
    self.home_preset_grid=Gtk.Grid(column_spacing=6,row_spacing=6); self.home_preset_grid.set_column_homogeneous(True)
    standard_box.pack_start(self.home_preset_grid,False,False,0)
    colorbook.append_page(standard_box,Gtk.Label(label='Standard'))
    gradients=Gtk.Grid(column_spacing=6,row_spacing=6); gradients.set_column_homogeneous(True)
    for n,(name,colors) in enumerate([("off", None), *engine.GRADIENT_PALETTES.items()]):
     button=Gtk.ToggleButton(); content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
     if colors:
      area=Gtk.DrawingArea(); area.set_size_request(80,26); area.connect('draw',self.draw_gradient,colors); content.pack_start(area,True,True,0)
     caption=Gtk.Label(label=name.replace('-',' ').title().replace('Wcag','WCAG')); caption.set_line_wrap(True); caption.set_max_width_chars(18); content.pack_start(caption,False,False,0); button.add(content)
     button.connect('clicked',self.pick_gradient,name); self.gradient_swatches[name]=button; gradients.attach(button,n%3,n//3,1,1)
    gradient_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6); gradient_box.pack_start(small_hint('GPU only: maps field intensity to a multicolor ramp. Off restores standard colors; custom background still applies.'),False,False,0); gradient_box.pack_start(gradients,False,False,0)
    colorbook.append_page(gradient_box,Gtk.Label(label='Gradient'))
    custom=Gtk.Grid(column_spacing=10,row_spacing=8); custom.set_border_width(8)
    colorbook.append_page(custom,Gtk.Label(label='Custom'))
    grid=custom
   for i,key in enumerate(keys.split(),offset):
    if key=='|':
     exp=Gtk.Expander(label={'Appearance':'Advanced appearance','Interaction':'Advanced interaction','Settings':'Advanced engine settings'}[group]); grid.attach(exp,0,i,3,1)
     inner=Gtk.Grid(column_spacing=10,row_spacing=8); inner.set_border_width(8); exp.add(inner); grid=inner
     continue
    a=ACTIONS[key]; label=Gtk.Label(label=NAMES.get(key,key.replace('_',' '))+(' *' if key in engine.LIVE_IMMUTABLE else ''),xalign=0)
    label.set_line_wrap(True); label.set_max_width_chars(25)
    if group!='Appearance': grid.attach(label,0,i,1,1)
    if key=='font':
     w=ChoiceButton(editable=True,font_preview=True)
     preferred=[line.split('\t')[0] for line in SCRIPT.with_name('font-support.tsv').read_text(encoding='utf-8').splitlines() if line.strip()]
     families={f.get_name().casefold():f.get_name() for f in self.get_pango_context().list_families()}
     mono={f.get_name() for f in self.get_pango_context().list_families() if f.is_monospace()}
     seen=set()
     for name in preferred:
      actual=families.get(name.casefold(),name); w.append(actual,actual); w.categories[actual]='Recommended fonts'; seen.add(actual.casefold())
      if name.casefold() not in families: w.unavailable.add(actual)
     for name in ['monospace']+sorted(mono,key=str.casefold):
      if name.casefold() in seen: continue
      seen.add(name.casefold()); w.append(name,name); w.categories[name]='Other installed fonts'
     w.entry.set_placeholder_text('Installed or custom font')
    elif key=='charset':
     w=ChoiceButton(editable=True,display_labels=True)
     categories={'ASCII':['standard','asciify','minimal','detailed','letters','technical','dense','levels70','terminal'], 'Shapes and blocks':['geometry','geometric','blocks','bullets','dots-fine','bars','bars-fine','quadrants','braille','braille-fine','stars'], 'Code and symbols':['binary','code','fish','circuit','circuit-fine','math','math-fine','numbers'], 'Japanese':['kanji','matrix','katakana']}
     for category,names in categories.items():
      for name in names:
       if name in engine.CHARSETS: w.append(name,name.replace('-',' ').title()); w.categories[name]=category; w.previews[name]=engine.CHARSETS[name]
     for name in sorted(set(engine.CHARSETS)-set(w.categories)):
      w.append(name,name.replace('-',' ').title()); w.categories[name]='Other'; w.previews[name]=engine.CHARSETS[name]
     w.entry.set_placeholder_text('Default or custom characters')
    elif a.choices:
     w=ChoiceButton(); [w.append(str(v), (effect_label(v) if key=='effect' else CHOICES.get(key,{}).get(v,str(v).replace("-"," ").title()))) for v in a.choices if key!='cursor' or v in ('lantern','wake','gravity','sandworm','off')]
    elif key in SLIDERS:
     lo,hi,step=SLIDERS[key]; w=Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,lo,hi,step); w.set_digits(2 if step<.1 else 1); w.set_value_pos(Gtk.PositionType.RIGHT)
    elif isinstance(a.default,bool): w=Gtk.CheckButton(label='Enabled')
    else: w=Gtk.Entry(); w.set_placeholder_text('Default' if a.default is None else str(a.default))
    w.set_hexpand(True); help_text=HELP.get(key,a.help or NAMES.get(key,key)); w.set_tooltip_text(help_text); label.set_tooltip_text(help_text)
    field=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3); field.pack_start(w,False,False,0)
    hint=Gtk.Label(label=help_text,xalign=0); hint.set_line_wrap(True); hint.set_max_width_chars(62); hint.get_style_context().add_class('dim-label'); field.pack_start(hint,False,False,0); hint.set_no_show_all(True)
    attrs=Pango.AttrList(); attrs.insert(Pango.attr_scale_new(.85)); hint.set_attributes(attrs); hint.show()
    if group=='Appearance':
     field.pack_start(label,False,False,0); field.reorder_child(label,0); grid.attach(field,0,i,3,1)
    else: grid.attach(field,1,i,1,1)
    self.widgets[key]=w; self.labels[key]=label; self.hints[key]=hint; self.fields[key]=field
    if key in ('palette','gradient'):
     label.set_no_show_all(True); field.set_no_show_all(True)
    if key in COLORS:
     b=Gtk.ColorButton(); b.connect('color-set',lambda b,w=w: w.set_text('#{:02x}{:02x}{:02x}'.format(*tuple(round(x*255) for x in (b.get_rgba().red,b.get_rgba().green,b.get_rgba().blue))))); grid.attach(b,2,i,1,1); self.color_buttons[key]=b
   if group=='Colors':
    self.build_color_presets(grid,i+1)
   if group=='Settings':
    actions=Gtk.Box(spacing=6)
    for caption,cb in [('Reload',self.reload),('Restore defaults',self.confirm_reset)]:
     button=Gtk.Button(label=caption); button.connect('clicked',cb); actions.pack_start(button,False,False,0)
    grid.attach(actions,0,i+1,3,1)
  game_box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14); game_box.set_border_width(20)
  gaming=ChoiceButton()
  for key,label in [('off','Off'),('monitor','Pause affected monitor'),('all','Pause all monitors'),('reduce','Limit affected monitor to 5 FPS')]: gaming.append(key,label)
  self.widgets['gaming_mode']=gaming
  game_box.pack_start(Gtk.Label(label='Gaming Mode (experimental)',xalign=0),False,False,0)
  game_box.pack_start(gaming,False,False,0)
  game_box.pack_start(small_hint('KDE Wayland / GPU only. Fullscreen applications trigger the selected behavior. Apply and save to activate. CPU rendering is unaffected.'),False,False,0)
  delay=ChoiceButton()
  for key,label in [("0","Immediately"),("1","1 second"),("3","3 seconds"),("5","5 seconds")]: delay.append(key,label)
  self.widgets["gaming_resume_delay"]=delay
  game_box.pack_start(Gtk.Label(label="Resume delay",xalign=0),False,False,0)
  game_box.pack_start(delay,False,False,0)
  game_box.pack_start(small_hint("Wait before restoring normal rendering after fullscreen ends."),False,False,0)
  gaming.connect("changed",lambda *_: delay.set_sensitive(gaming.get_active_id()!="off"))
  game_scroll=Gtk.ScrolledWindow(); game_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC); game_scroll.add(game_box); add_page(game_scroll,'Gaming Mode')
  perf=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14); perf.set_border_width(20)
  perf.pack_start(Gtk.Label(label='Real-time wallpaper performance',xalign=0),False,False,0)
  self.perf_labels={}; self.cpu_previous=None
  for key,title in [('state','Engine status'),('gaming','Gaming Mode status'),('renderer','Renderer'),('screens','Monitors reporting data'),('fps','FPS per monitor'),('ms','Draw time per frame'),('cpu','Engine CPU (100% = one core)'),('ram','Resident memory (RAM)')]:
   line=Gtk.Box(spacing=12); line.pack_start(Gtk.Label(label=title,xalign=0),True,True,0)
   value=Gtk.Label(label='—',xalign=1); line.pack_end(value,False,False,0); self.perf_labels[key]=value; (game_box if key=='gaming' else perf).pack_start(line,False,False,0)
  hint=small_hint('Updated every second. FPS measures drawn frames, not frames presented by the compositor. GPU draw time measures CPU submission work, not actual GPU execution time. CPU and RAM exclude the GUI.'); perf.pack_start(hint,False,False,0)
  perf_scroll=Gtk.ScrolledWindow(); perf_scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC); perf_scroll.add(perf); add_page(perf_scroll,'Performance')
  ub=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5)
  ub.pack_start(Gtk.Label(label='Software Updates — '+updates.VERSION,xalign=0),False,False,0)
  for k,label in [('auto','Check for updates automatically'),('pre','Include pre-releases')]:
   toggle=Gtk.CheckButton(label=label); toggle.set_active(self.update_prefs[k]); toggle.connect('toggled',self.update_toggle,k); ub.pack_start(toggle,False,False,0)
   ub.pack_start(small_hint({'auto':'Check GitHub once when opening the Control Center.','pre':'Include alpha, beta and release candidate versions.'}[k]),False,False,0)
  self.update_button=Gtk.Button(label='Check for updates'); self.update_button.connect('clicked',lambda *_:self.check_updates(True)); ub.pack_start(self.update_button,False,False,0)
  self.update_hint=small_hint('Last successful check: '+(self.update_prefs.get('last') or 'Never')); ub.pack_start(self.update_hint,False,False,0)
  if os.environ.get('ASCIIWALL_TEST_UPDATE')=='1':
   demo=Gtk.Button(label='Preview update dialog (test only)'); demo.connect('clicked',lambda *_:self.update_result({'tag_name':'v99.0.0-alpha','body':'Simulation only. No files will be changed.'},None,True,True)); ub.pack_start(demo,False,False,0)
  ub.pack_start(Gtk.Separator(),False,False,4)
  ub.set_border_width(10)
  ub.pack_start(Gtk.Label(label='Changelog',xalign=0),False,False,0)
  try: changes=SCRIPT.with_name('CHANGELOG.md').read_text(encoding='utf-8')
  except (OSError,UnicodeError): changes='Local changelog is unavailable.'
  changelog=Gtk.TextView(); changelog.set_editable(False); changelog.set_cursor_visible(False)
  changelog.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
  changelog.set_name('asciiwall-changelog')
  log_css=Gtk.CssProvider()
  log_css.load_from_data(b'''
  #asciiwall-changelog,
  #asciiwall-changelog text {
      background-color: transparent;
      background-image: none;
  }
  ''')
  Gtk.StyleContext.add_provider_for_screen(
      self.get_screen(), log_css,
      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2)
  changelog.set_left_margin(12); changelog.set_right_margin(12)
  changelog.set_top_margin(8); changelog.set_bottom_margin(8)
  buf=changelog.get_buffer()
  buf.create_tag('version',weight=Pango.Weight.BOLD,scale=1.15,pixels_above_lines=10,pixels_below_lines=6)
  buf.create_tag('heading',weight=Pango.Weight.BOLD,pixels_above_lines=8,pixels_below_lines=4)
  buf.create_tag('bullet',left_margin=12,indent=-10,pixels_below_lines=4)
  buf.create_tag('code',family='monospace',left_margin=12)
  buf.create_tag('separator',scale=0.8)
  in_code=False; seen_version=False
  for line in changes.splitlines():
   if line.strip().startswith('```'):
    in_code=not in_code; continue
   if in_code:
    buf.insert_with_tags_by_name(buf.get_end_iter(),line+'\n','code'); continue
   if line.strip()=='# Changelog': continue
   if line.startswith('## '):
    if seen_version: buf.insert_with_tags_by_name(buf.get_end_iter(),'────────────────────────\n','separator')
    seen_version=True
    buf.insert_with_tags_by_name(buf.get_end_iter(),line[3:]+'\n','version')
   elif line.startswith('### '):
    buf.insert_with_tags_by_name(buf.get_end_iter(),line[4:]+'\n','heading')
   elif line.startswith('- '):
    buf.insert_with_tags_by_name(buf.get_end_iter(),'• '+line[2:]+'\n','bullet')
   else: buf.insert(buf.get_end_iter(),line+'\n')
  log_scroll=Gtk.ScrolledWindow(); log_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
  log_scroll.set_overlay_scrolling(False); log_scroll.set_min_content_height(120)
  log_scroll.set_shadow_type(Gtk.ShadowType.IN); log_scroll.add(changelog)
  ub.pack_start(log_scroll,True,True,0)
  add_page(ub,'Updates')
  sidebar.select_row(sidebar.get_row_at_index(0))
  GLib.timeout_add(1000,self.update_performance)
  row=Gtk.Box(spacing=6); row.set_margin_end(0); outer.pack_start(row,False,False,0)
  for label,cb in [('Apply and save',self.apply),('Start / restart',self.start),('Stop',self.stop)]:
   b=Gtk.Button(label=label); b.connect('clicked',cb); row.pack_start(b,True,True,0)
   if cb==self.apply: b.get_style_context().add_class('suggested-action')
  self.status=Gtk.Label(xalign=0); self.status.set_line_wrap(True); outer.pack_start(self.status,False,False,0)
  self.reload(); self.show_all()
  if self.update_prefs['auto']: GLib.idle_add(self.check_updates,False)
  self.autostart_toggle.connect('toggled',self.change_autostart)
  self.widgets['palette'].connect('changed',self.sync_palette)
  self.widgets['gradient'].connect('changed',self.sync_gradient)
  for key in ('finish','finish_mix','mark','texture','cursor','gradient','renderer','effect','storage_mode'):
   self.widgets[key].connect('changed',self.sync_controls)
  self.sync_palette(); self.sync_gradient(); self.sync_controls()
  self.refresh_color_preview()
 def build_color_presets(self,grid,row):
  self.preset_path=Path(engine.live_conf_path()).with_name('color-presets.json')
  self.color_presets={}; self.presets_readable=True
  try:
   data=json.loads(self.preset_path.read_text(encoding='utf-8'))
   if not isinstance(data,dict): raise TypeError('Invalid preset file')
   for colors in data.values():
    if not isinstance(colors,list) or len(colors)!=3 or not all(isinstance(c,str) for c in colors): raise ValueError('Invalid preset colors')
    for c in colors: engine.parse_color(c)
   self.color_presets=data
  except FileNotFoundError: pass
  except (OSError,ValueError,TypeError): self.presets_readable=False
  panel=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8)
  panel.pack_start(Gtk.Separator(),False,False,0)
  panel.pack_start(Gtk.Label(label='Custom color presets',xalign=0),False,False,0)
  panel.pack_start(small_hint('Save the current three colors as a named preset. Loading a preset turns off the gradient; Apply and save updates the wallpaper.'),False,False,0)
  self.custom_preview=Gtk.DrawingArea(); self.custom_preview.set_size_request(160,70)
  self.custom_preview.connect('draw',self.draw_custom_preview); panel.pack_start(self.custom_preview,False,False,0)
  self.preset_name=Gtk.Entry(); self.preset_name.set_placeholder_text('Preset name'); self.preset_name.set_max_length(80)
  actions=Gtk.Box(spacing=6); actions.pack_start(self.preset_name,True,True,0)
  save=Gtk.Button(label='Save preset'); save.connect('clicked',self.save_color_preset); actions.pack_start(save,False,False,0); panel.pack_start(actions,False,False,0)
  self.preset_grid=Gtk.Grid(column_spacing=6,row_spacing=6); self.preset_grid.set_column_homogeneous(True); panel.pack_start(self.preset_grid,False,False,0)
  grid.attach(panel,0,row,3,1)
  for key in ('color','accent','bg','palette'):
   self.widgets[key].connect('changed',self.refresh_color_preview)
  self.rebuild_color_presets()
  if not self.presets_readable:
   save.set_sensitive(False); panel.pack_start(small_hint('Preset file could not be read. It has not been overwritten.'),False,False,0)
 def current_custom_colors(self):
  ink,accent,bg=engine.PALETTES.get(self.widgets['palette'].get_active_id(),engine.PALETTES['graphite'])
  raw=[self.widgets[k].get_text().strip() for k in ('color','accent','bg')]
  rgb=engine.parse_color(raw[0] or ink)
  values=[rgb,engine.parse_color(raw[1]) if raw[1] else engine.lighten(rgb,.55) if raw[0] else engine.parse_color(accent),engine.parse_color(raw[2] or bg)]
  return ['#{:02x}{:02x}{:02x}'.format(*tuple(round(x*255) for x in v)) for v in values]
 def refresh_color_preview(self,*_):
  if not hasattr(self,'custom_preview'): return
  try:
   colors=self.current_custom_colors()
   for key,color in zip(('color','accent','bg'),colors):
    rgba=Gdk.RGBA(); rgba.parse(color); self.color_buttons[key].set_rgba(rgba)
  except ValueError: pass
  self.custom_preview.queue_draw()
 def draw_custom_preview(self,w,cr):
  try: colors=self.current_custom_colors()
  except ValueError: return False
  return self.draw_swatch(w,cr,colors)
 def persist_color_presets(self,data):
  if not self.presets_readable: return False
  temp=None
  try:
   self.preset_path.parent.mkdir(parents=True,exist_ok=True)
   with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.preset_path.parent,delete=False) as f:
    temp=Path(f.name); json.dump(data,f,ensure_ascii=False,indent=2); f.write('\n')
   os.replace(temp,self.preset_path)
  except OSError as e:
   if temp is not None:
    try: temp.unlink(missing_ok=True)
    except OSError: pass
   self.status.set_text('Could not save presets: '+str(e)); return False
  self.color_presets=data; self.rebuild_color_presets(); return True
 def preset_confirm(self,message):
  d=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text=message)
  result=d.run(); d.destroy(); return result==Gtk.ResponseType.OK
 def save_color_preset(self,*_):
  name=self.preset_name.get_text().strip()
  if not name: self.status.set_text('Enter a preset name.'); return
  try: colors=self.current_custom_colors()
  except ValueError: self.status.set_text('Enter valid hexadecimal colors.'); return
  if name in self.color_presets and not self.preset_confirm('Replace preset '+name+'?'): return
  if self.persist_color_presets({**self.color_presets,name:colors}): self.status.set_text('Preset saved: '+name)
 def load_color_preset(self,button,name):
  self.widgets['gradient'].set_active_id('off')
  for key,color in zip(('color','accent','bg'),self.color_presets[name]): self.widgets[key].set_text(color)
  self.preset_name.set_text(name); self.refresh_color_preview(); self.status.set_text('Preset loaded. Click Apply and save to use it.')
 def rename_color_preset(self,button,name):
  d=Gtk.Dialog(title='Rename preset',transient_for=self,modal=True); d.add_button('Cancel',Gtk.ResponseType.CANCEL); d.add_button('Rename',Gtk.ResponseType.OK)
  entry=Gtk.Entry(); entry.set_max_length(80); entry.set_text(name); d.get_content_area().pack_start(entry,False,False,8); d.show_all(); result=d.run(); new=entry.get_text().strip(); d.destroy()
  if result!=Gtk.ResponseType.OK or new==name: return
  if not new or new in self.color_presets: self.status.set_text('Choose a new, unique preset name.'); return
  data={new if k==name else k:v for k,v in self.color_presets.items()}
  if self.persist_color_presets(data): self.preset_name.set_text(new); self.status.set_text('Preset renamed.')
 def delete_color_preset(self,button,name):
  if not self.preset_confirm('Delete preset '+name+'?'): return
  if self.persist_color_presets({k:v for k,v in self.color_presets.items() if k!=name}):
   if self.preset_name.get_text()==name: self.preset_name.set_text('')
   self.status.set_text('Preset deleted.')
 def rebuild_color_presets(self):
  for child in self.preset_grid.get_children(): self.preset_grid.remove(child)
  for i,(name,colors) in enumerate(sorted(self.color_presets.items(),key=lambda item:item[0].casefold())):
   card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3); button=Gtk.Button(); content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
   area=Gtk.DrawingArea(); area.set_size_request(100,48); area.connect('draw',self.draw_swatch,colors); content.pack_start(area,False,False,0)
   label=Gtk.Label(label=name); label.set_line_wrap(True); label.set_max_width_chars(20); content.pack_start(label,False,False,0); button.add(content); button.connect('clicked',self.load_color_preset,name); card.pack_start(button,False,False,0)
   controls=Gtk.Box(spacing=3)
   for caption,callback in [('Rename',self.rename_color_preset),('Delete',self.delete_color_preset)]:
    b=Gtk.Button(label=caption); b.connect('clicked',callback,name); controls.pack_start(b,True,True,0)
   card.pack_start(controls,False,False,0); self.preset_grid.attach(card,i%3,i//3,1,1)
  self.preset_grid.show_all()
  for child in self.home_preset_grid.get_children(): self.home_preset_grid.remove(child)
  for i,(name,colors) in enumerate(sorted(self.color_presets.items(),key=lambda item:item[0].casefold())):
   button=Gtk.Button(); content=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
   area=Gtk.DrawingArea(); area.set_size_request(80,36); area.connect('draw',self.draw_swatch,colors)
   content.pack_start(area,True,True,0)
   label=Gtk.Label(label=name); label.set_ellipsize(Pango.EllipsizeMode.END); label.set_max_width_chars(20)
   content.pack_start(label,False,False,0); button.add(content); button.set_tooltip_text(name)
   button.connect('clicked',self.load_color_preset,name); self.home_preset_grid.attach(button,i%3,i//3,1,1)
  self.home_preset_hint.set_text('Select a saved palette. Manage presets in the Custom tab.' if self.color_presets else 'No saved presets yet. Create one in the Custom tab.')
  self.home_preset_grid.show_all()
 def startup_tokens(self):
  return engine.pairs_to_tokens([(k.replace('_','-'),v) for k,v in self.values().items() if k in engine.LIVE_IMMUTABLE and v!=''])
 def refresh_autostart(self):
  self.syncing_autostart=True
  try: self.autostart_toggle.set_active(autostart.enabled())
  except (OSError,ValueError) as e: self.status.set_text('Autostart: '+str(e))
  finally: self.syncing_autostart=False
 def change_autostart(self,button):
  if getattr(self,'syncing_autostart',False): return
  try:
   autostart.configure(button.get_active(),self.startup_tokens())
   self.status.set_text('Autostart enabled.' if button.get_active() else 'Autostart disabled.')
  except (OSError,ValueError) as e:
   self.refresh_autostart(); self.status.set_text('Autostart: '+str(e))
 def pick_gradient(self,button,name):
  if getattr(self,'syncing_gradient',False): return
  self.widgets['gradient'].set_active_id(name); self.sync_gradient()
 def sync_gradient(self,*_):
  self.syncing_gradient=True
  try:
   for key,b in self.gradient_swatches.items():
    active=key==self.widgets['gradient'].get_active_id(); b.set_active(active)
    (b.get_style_context().add_class if active else b.get_style_context().remove_class)('suggested-action')
   self.sync_palette()
  finally: self.syncing_gradient=False
 def draw_gradient(self,w,cr,colors):
  import cairo
  width=w.get_allocated_width(); height=w.get_allocated_height(); pattern=cairo.LinearGradient(0,0,width,0)
  for i,color in enumerate(colors): pattern.add_color_stop_rgb(i/(len(colors)-1),*engine.parse_color(color))
  cr.set_source(pattern); cr.rectangle(0,0,width,height); cr.fill(); return False
 def sync_controls(self,*_):
  value=lambda key:self.widgets[key].get_active_id()
  finish=value('finish'); effect=value('effect'); renderer=value('renderer')
  gpu=renderer!='cpu' and effect not in engine.CPU_ONLY and (renderer=='gl' or effect in engine.GL_ONLY)
  descriptions={'legacy':'Original drawing style; uses Element shape.','plain':'Smooth field without glyphs.','chars':'Character coverage over the smooth field.','hybrid':'Characters mixed with a luminous field.','grain':'Grain texture over the field.','grad':'Smooth gradient field.','bayer':'Ordered dithering pattern.','dots':'Halftone dots.','blue-noise':'Irregular fine dithering.'}
  self.hints['finish'].set_text(descriptions.get(finish,HELP['finish']))
  self.labels['finish_intensity'].set_text('Character intensity' if finish in ('chars','hybrid') else 'Finish intensity')
  self.hints['finish_intensity'].set_text('0 = smooth field; 1 = full selected finish. Legacy ignores this control.')
  def enable(key,active):
   self.widgets[key].set_sensitive(active); self.labels[key].set_visible(active and key not in ('palette','gradient')); self.fields[key].set_visible(active and key not in ('palette','gradient'))
  for key in ('finish','finish_mix','gradient'): enable(key,gpu)
  enable('finish_intensity',gpu and finish!='legacy'); enable('mix_amount',gpu and value('finish_mix')!='off')
  enable('mark',not gpu or finish=='legacy')
  glyphs=not gpu or finish in ('chars','hybrid') or (finish=='legacy' and value('mark')=='glyph')
  enable('texture',glyphs); enable('charset',glyphs and (not gpu or value('texture')!='letters'))
  for b in self.gradient_swatches.values(): b.set_sensitive(gpu)
  enable('trail_radius',gpu and value('cursor')!='off')
  enable('trail_fade',gpu and value('cursor') in ('wake','sandworm'))
  for key in ('gravity_strength','gravity_horizon','gravity_ring','gravity_smoothness'): enable(key,gpu and value('cursor')=='gravity')
  for key in ('sandworm_intensity','sandworm_dispersion'): enable(key,gpu and value('cursor')=='sandworm')
  enable('cursor',gpu)
  self.interaction_hint.set_visible(not gpu)
  self.hints['trail_radius'].set_text('Controls the radius of the gravitational field in pixels.' if value('cursor')=='gravity' else HELP['trail_radius'])
  enable('bpm',gpu and effect in ('topographic','ribbon'))
  for key in ('sandstorm_scale', 'sandstorm_wind', 'sandstorm_storm', 'sandstorm_density'):
   enable(key,gpu and effect=='sandstorm')
  enable('storage_mode',gpu and effect=='constellation')
  enable('storage_path',gpu and effect=='constellation' and value('storage_mode')=='selected')
  enable('storage_interval',gpu and effect=='constellation' and value('storage_mode')!='static')
  enable('word',effect=='field')
  enable('density',effect in ('rain','stars'))
  enable('image',effect=='image'); enable('color_mode',effect=='image'); enable('shimmer',effect=='image'); enable('rain_chars',effect=='rain')
  self.widgets['finish'].set_tooltip_text(descriptions.get(finish,HELP['finish']))
  self.widgets['finish_intensity'].set_tooltip_text(self.hints['finish_intensity'].get_text())
  self.hints['cursor'].set_text({'lantern':'Local illumination around the pointer.','wake':'A persistent wave-like trail follows cursor movement; faster motion produces stronger distortion.','gravity':'Compresses the ASCII field into a singularity with a luminous ring.','sandworm':'A burrowing trail displaces the field, raising sand-like ridges that gradually fade.','off':'Mouse interaction disabled.'}.get(value('cursor'),HELP['cursor']))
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
     values['gaming']=data.get('gaming_status','Restart engine to update')
     monitors=[m for m in data['monitors'] if 0<=now-m['timestamp']<4]
     if monitors:
      values['renderer']=monitors[0]['renderer']; values['screens']=str(len(monitors))
      values['fps']='\n'.join(f"{m.get('name','Display')}: {m['fps']:.1f}" for m in monitors)
      values['ms']=' / '.join(f"{m['ms']:.2f} ms" for m in monitors)
   except (OSError,ValueError,KeyError,TypeError): pass
  else: self.cpu_previous=None
  for key,value in values.items(): self.perf_labels[key].set_text(value)
  return True
 def pick_palette(self,button,name):
  if getattr(self,'syncing',False): return
  self.widgets['palette'].set_active_id(name); self.widgets['gradient'].set_active_id('off'); self.sync_palette()
 def sync_palette(self,*_):
  name=self.widgets['palette'].get_active_id()
  self.syncing=True
  try:
   for key,b in self.swatches.items():
    active=key==name and self.widgets['gradient'].get_active_id()=='off'; b.set_active(active)
    (b.get_style_context().add_class if active else b.get_style_context().remove_class)('suggested-action')
  finally: self.syncing=False
 def draw_swatch(self,w,cr,colors):
  width=w.get_allocated_width(); height=w.get_allocated_height(); ink,accent,bg=map(engine.parse_color,colors)
  size=8; dx=max(4,size*.65); dy=max(6,size*1.05)
  cr.set_source_rgb(*bg); cr.paint(); cr.select_font_face('monospace'); cr.set_font_size(size)
  for j in range(int(height/dy)):
   for i in range(int(width/dx)):
    px=i*dx; py=j*dy; x=px/max(width,1)*12; y=py/max(height,1)*6
    z=math.sin(x*.8+math.sin(y)*1.5)+math.cos(y*1.3+x*.35)
    a=abs(math.sin(z*3.4))**5
    if a<.08: continue
    c=accent if a>.82 else ink; cr.set_source_rgba(*c,min(1,a))
    glyph='.:+*#@'[min(5,int(a*6))]
    cr.move_to(px,py+size); cr.show_text(glyph)
  return False
 def values(self):
  return {k: (w.entry_value() if k in ('font','charset') else w.get_active_id() if isinstance(w,ChoiceButton) else ('on' if w.get_active() else 'off') if isinstance(w,Gtk.CheckButton) else str(w.get_value()) if isinstance(w,Gtk.Scale) else w.get_text()) for k,w in self.widgets.items()}
 def reload(self,*_):
  self.refresh_autostart()
  try: args=PARSER.parse_args(next(iter(running_engines().values()),[])+engine.pairs_to_tokens(engine.read_live_pairs()))
  except (ValueError,SystemExit,argparse.ArgumentError) as e: self.status.set_text('Invalid configuration: '+str(e)); return
  for k,w in self.widgets.items():
   v=getattr(args,k)
   if k=='cursor' and v in ('ripple','resonance','fluid'): v='wake'
   if k=='cursor' and v not in ('lantern','wake','gravity','sandworm','off'): v='lantern'
   if k=='charset':
    if not w.set_active_id(v): w.entry.set_text(str(v or ''))
   elif k=='font': w.entry.set_text(str(v or 'monospace'))
   elif isinstance(w,ChoiceButton): w.set_active_id(str(v))
   elif isinstance(w,Gtk.CheckButton): w.set_active(bool(v))
   elif isinstance(w,Gtk.Scale): w.set_value(float(v))
   else: w.set_text('' if v is None else str(v))
  self.baseline=self.values(); self.colorbook.set_current_page(1 if self.widgets['gradient'].get_active_id()!='off' else 0); self.status.set_text('Wallpaper is running.' if running_engines() else 'Wallpaper is stopped. Click Start.')
 def call(self,args):
  p=subprocess.run([sys.executable,str(SCRIPT),*args],check=False,capture_output=True,text=True)
  self.status.set_text((p.stdout+'\n'+p.stderr).strip()); return p.returncode==0
 def apply(self,*_):
  vals=self.values(); changed=[k for k,v in vals.items() if v!=self.baseline.get(k) and k not in engine.LIVE_IMMUTABLE]
  if not changed: self.status.set_text('Restart required for pending settings.' if any(vals[k]!=self.baseline.get(k) for k in vals if k in engine.LIVE_IMMUTABLE) else 'No changes to save.'); return True
  # Empty optional text is accepted by engine for color/charset; image may be required.
  ok=self.call(['--set',*[k.replace('_','-')+'='+vals[k] for k in changed]])
  if ok:
   for k in changed:self.baseline[k]=vals[k]
   pending=any(vals[k]!=self.baseline.get(k) for k in vals if k in engine.LIVE_IMMUTABLE)
   self.status.set_text('Settings saved. Restart required.' if pending or 'effect' in changed else 'Settings saved successfully.')
  return ok
 def confirm_reset(self,*_):
  dialog=Gtk.MessageDialog(transient_for=self,modal=True,message_type=Gtk.MessageType.QUESTION,buttons=Gtk.ButtonsType.OK_CANCEL,text='Restore default settings?')
  dialog.format_secondary_text('Wallpaper settings will be reset. Named color presets will be kept.'); response=dialog.run(); dialog.destroy()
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
  try:
   if autostart.enabled() and autostart.MARKER in autostart.read_entry().splitlines():
    autostart.configure(True,self.startup_tokens())
  except (OSError,ValueError) as e: self.status.set_text('Autostart: '+str(e)); return
  if not self.stop(): return
  tokens=engine.pairs_to_tokens([(k.replace('_','-'),v) for k,v in vals.items() if v!=''])
  self.proc=subprocess.Popen([sys.executable,str(SCRIPT),*tokens],start_new_session=True); self.status.set_text('Wallpaper started.')
  GLib.timeout_add(1200,self.check_process,self.proc)
 def update_toggle(self,widget,k):
  self.update_prefs[k]=widget.get_active()
  try: updates.save(self.update_prefs)
  except OSError as e: self.status.set_text(str(e))
 def check_updates(self,manual=False):
  if self.update_busy: return False
  self.update_busy=True
  self.update_button.set_sensitive(False); self.update_hint.set_text('Checking for updates…')
  if manual: self.status.set_text('Checking for updates…')
  def work():
   try: GLib.idle_add(self.update_result,updates.check(self.update_prefs['pre']),None,manual)
   except Exception as e: GLib.idle_add(self.update_result,None,str(e),manual)
  threading.Thread(target=work,daemon=True).start(); return False
 def update_result(self,release,error,manual,demo=False):
  self.update_busy=False; self.update_button.set_sensitive(True)
  if not demo:
   if not error:
    self.update_prefs['last']=datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z')
    try: updates.save(self.update_prefs)
    except OSError as e: self.status.set_text(str(e))
   self.update_hint.set_text(('Check failed: '+error) if error else ('Last successful check: '+self.update_prefs['last']))
  if error or not release:
   if manual: self.status.set_text('Update check failed: '+error if error else 'You are up to date.')
   return False
  tag=release['tag_name']
  if not manual and tag==self.update_prefs['skip']: return False
  d=Gtk.Dialog(title='Update available',transient_for=self,modal=True)
  d.add_button('Skip version',1); d.add_button('Later',Gtk.ResponseType.CANCEL); d.add_button('Update now',Gtk.ResponseType.OK)
  box=d.get_content_area(); box.set_spacing(8); box.set_border_width(12)
  box.pack_start(Gtk.Label(label='Installed: '+updates.VERSION+'   Available: '+tag,xalign=0),False,False,0)
  link=Gtk.Button(label='View full release notes on GitHub'); link.connect('clicked',lambda *_: webbrowser.open(updates.REPO+('/releases' if demo else '/releases/tag/'+tag))); box.pack_start(link,False,False,0)
  scroll=Gtk.ScrolledWindow(); scroll.set_size_request(500,230); view=Gtk.TextView(); view.set_editable(False); view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR); view.get_buffer().set_text(release.get('body') or 'See release notes on GitHub.'); scroll.add(view); box.pack_start(scroll,True,True,0)
  box.pack_start(Gtk.Label(label='Updates require a clean main checkout. Settings are preserved.',xalign=0),False,False,0)
  d.show_all(); response=d.run(); d.destroy()
  if demo:
   self.status.set_text('Update preview completed. No files or preferences changed.'); return False
  if response==1:
   self.update_prefs['skip']=tag
   try: updates.save(self.update_prefs)
   except OSError as e: self.status.set_text(str(e))
  elif response==Gtk.ResponseType.OK:
   self.update_busy=True; self.update_button.set_sensitive(False); self.status.set_text('Installing update…')
   self.get_application().hold()
   def work():
    try: updates.install(tag); GLib.idle_add(self.update_finished,None)
    except Exception as e: GLib.idle_add(self.update_finished,str(e))
   threading.Thread(target=work,daemon=False).start()
  return False
 def update_finished(self,error):
  self.update_busy=False; self.update_button.set_sensitive(True)
  self.get_application().release()
  self.status.set_text('Update failed: '+error if error else 'Update installed. Close and reopen Control Center, then restart wallpaper.')
  return False
 def check_process(self,p):
  if p.poll() is not None:self.status.set_text('Wallpaper exited with code '+str(p.returncode)+'. Check the control panel terminal.')
  return False

if __name__=='__main__':
 GLib.set_prgname("org.asciiwall.ControlCenter")
 app=Gtk.Application(application_id="org.asciiwall.ControlCenter")
 def activate(app):
  win=app.get_active_window()
  if win is None: win=Panel(app)
  win.present()
 app.connect("activate",activate)
 app.run(sys.argv)
