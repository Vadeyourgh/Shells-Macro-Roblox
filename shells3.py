import cv2
import numpy as np
import pyautogui
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import time
import mss
import threading
import json
import os
import keyboard   # pip install keyboard

pyautogui.FAILSAFE = True

# ===========================
# CONFIG PATH
# ===========================
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "macro_config.json")

# ===========================
# STATE
# ===========================
region      = None
running     = False
last_click  = 0
color1_hsv  = None   # TARGET (zona diam)
color2_hsv  = None   # BAR (yang bergerak)
click_count = [0]

debug_data = {
    "frame": None, "mask1": None, "mask2": None,
    "overlap": None, "combined": None,
    "overlap_count": 0,
    "lock": threading.Lock()
}

DEBUG_W = 280
DEBUG_H = 90

# ===========================
# SAVE / LOAD CONFIG
# ===========================
def save_config():
    cfg = {
        "region":     region,
        "color1_hsv": [int(x) for x in color1_hsv] if color1_hsv is not None else None,
        "color2_hsv": [int(x) for x in color2_hsv] if color2_hsv is not None else None,
        "hue_tol":    int(slider_h.get()),
        "sat_tol":    int(slider_s.get()),
        "val_tol":    int(slider_v.get()),
        "threshold":  int(slider_threshold.get()),
        "cooldown":   int(slider_cooldown.get()),
    }
    try:
        with open(CONFIG_FILE, "w") as f:
            json.dump(cfg, f, indent=2)
        lbl_save_status.config(text="✓ Tersimpan", fg="#00cc66")
        root.after(2000, lambda: lbl_save_status.config(text=""))
    except Exception as ex:
        lbl_save_status.config(text=f"✗ Gagal: {ex}", fg="#ff5555")

def load_config():
    global region, color1_hsv, color2_hsv

    if not os.path.exists(CONFIG_FILE):
        lbl_save_status.config(text="⚠ Tidak ada config", fg="#ffaa00")
        root.after(2000, lambda: lbl_save_status.config(text=""))
        return

    try:
        with open(CONFIG_FILE, "r") as f:
            cfg = json.load(f)

        # Region
        region = cfg.get("region")
        if region:
            lbl_area.config(
                text=f"  {region['width']}×{region['height']} px  @  ({region['left']}, {region['top']})")

        # Color 1
        c1 = cfg.get("color1_hsv")
        if c1:
            color1_hsv = np.array(c1, dtype=np.uint8)
            _update_color_label(1, color1_hsv)

        # Color 2
        c2 = cfg.get("color2_hsv")
        if c2:
            color2_hsv = np.array(c2, dtype=np.uint8)
            _update_color_label(2, color2_hsv)

        # Sliders
        slider_h.set(cfg.get("hue_tol", 10))
        slider_s.set(cfg.get("sat_tol", 80))
        slider_v.set(cfg.get("val_tol", 80))
        slider_threshold.set(cfg.get("threshold", 5))
        slider_cooldown.set(cfg.get("cooldown", 120))

        update_status_indicator()
        lbl_save_status.config(text="✓ Config dimuat", fg="#00cc66")
        root.after(2000, lambda: lbl_save_status.config(text=""))

    except Exception as ex:
        lbl_save_status.config(text=f"✗ Load gagal: {ex}", fg="#ff5555")

def _update_color_label(num, hsv):
    """Rebuild color label with background color from HSV."""
    bgr  = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0][0]
    r, g, b = int(bgr[2]), int(bgr[1]), int(bgr[0])
    hex_c  = "#{:02x}{:02x}{:02x}".format(r, g, b)
    bright = r * 0.299 + g * 0.587 + b * 0.114
    fg     = "white" if bright < 140 else "black"
    if num == 1:
        lbl_color1.config(
            text=f"  TARGET  H={hsv[0]} S={hsv[1]} V={hsv[2]}  #{r:02x}{g:02x}{b:02x}",
            bg=hex_c, fg=fg)
    else:
        lbl_color2.config(
            text=f"  BAR     H={hsv[0]} S={hsv[1]} V={hsv[2]}  #{r:02x}{g:02x}{b:02x}",
            bg=hex_c, fg=fg)

# ===========================
# PICK COLOR
# ===========================
def pick_color(mode):
    root.withdraw()

    overlay = tk.Toplevel()
    overlay.attributes('-fullscreen', True)
    overlay.attributes('-alpha', 0.01)
    overlay.config(bg='black')
    overlay.lift()
    overlay.focus_force()

    canvas = tk.Canvas(overlay, cursor="cross", bg="black")
    canvas.pack(fill=tk.BOTH, expand=True)

    def on_click(event):
        global color1_hsv, color2_hsv
        x, y = event.x_root, event.y_root
        with mss.mss() as s:
            captured = np.array(s.grab({
                "top": max(0, y - 1), "left": max(0, x - 1),
                "width": 3, "height": 3
            }))
        bgr     = captured[:, :, :3]
        avg_bgr = bgr.reshape(-1, 3).mean(axis=0).astype(np.uint8)
        hsv     = cv2.cvtColor(np.uint8([[avg_bgr]]), cv2.COLOR_BGR2HSV)[0][0]

        if mode == "color1":
            color1_hsv = hsv
            _update_color_label(1, hsv)
        else:
            color2_hsv = hsv
            _update_color_label(2, hsv)

        overlay.destroy()
        root.deiconify()
        update_status_indicator()

    overlay.bind("<Escape>", lambda e: (overlay.destroy(), root.deiconify()))
    canvas.bind("<Button-1>", on_click)

# ===========================
# SELECT AREA
# ===========================
def select_area():
    global region
    root.withdraw()
    time.sleep(0.15)

    overlay = tk.Toplevel()
    overlay.attributes('-fullscreen', True)
    overlay.attributes('-alpha', 0.3)
    overlay.config(bg='black')
    overlay.lift()
    overlay.focus_force()

    canvas  = tk.Canvas(overlay, cursor="cross", bg="black")
    canvas.pack(fill=tk.BOTH, expand=True)
    start   = [0, 0]
    rect_id = [None]
    text_id = [None]

    def down(e):
        start[0], start[1] = e.x, e.y
        if rect_id[0]: canvas.delete(rect_id[0])
        rect_id[0] = canvas.create_rectangle(e.x, e.y, e.x, e.y,
                                              outline='#ff4444', width=2)
    def move(e):
        if rect_id[0]: canvas.coords(rect_id[0], start[0], start[1], e.x, e.y)
        if text_id[0]: canvas.delete(text_id[0])
        text_id[0] = canvas.create_text(
            e.x + 8, e.y + 8,
            text=f"{abs(e.x-start[0])}×{abs(e.y-start[1])}",
            fill="white", font=('Consolas', 9), anchor='nw')

    def up(e):
        global region
        x1, y1 = start
        x2, y2 = e.x, e.y
        if abs(x2-x1) < 5 or abs(y2-y1) < 5:
            overlay.destroy(); root.deiconify(); return
        region = {"left": min(x1,x2), "top": min(y1,y2),
                  "width": abs(x2-x1), "height": abs(y2-y1)}
        overlay.destroy()
        root.deiconify()
        lbl_area.config(
            text=f"  {region['width']}×{region['height']} px  @  ({region['left']}, {region['top']})")
        update_status_indicator()

    canvas.bind("<Button-1>", down)
    canvas.bind("<B1-Motion>", move)
    canvas.bind("<ButtonRelease-1>", up)

# ===========================
# HSV RANGE
# ===========================
def make_range(hsv, h_tol, s_tol, v_tol):
    lower = np.array([max(0,   int(hsv[0])-h_tol),
                      max(0,   int(hsv[1])-s_tol),
                      max(0,   int(hsv[2])-v_tol)])
    upper = np.array([min(180, int(hsv[0])+h_tol),
                      min(255, int(hsv[1])+s_tol),
                      min(255, int(hsv[2])+v_tol)])
    return lower, upper

# ===========================
# DETECT LOOP
# ===========================
def detect_loop():
    global last_click
    sct = mss.mss()

    while True:
        if not running or region is None or color1_hsv is None or color2_hsv is None:
            time.sleep(0.01); continue
        if region['width'] < 5 or region['height'] < 5:
            time.sleep(0.01); continue

        try:
            img = np.array(sct.grab(region))
        except Exception as ex:
            print(f"[GRAB ERROR] {ex}"); time.sleep(0.05); continue

        bgr       = img[:, :, :3].copy()
        hsv_frame = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

        h_tol = int(slider_h.get())
        s_tol = int(slider_s.get())
        v_tol = int(slider_v.get())

        c1_low, c1_up = make_range(color1_hsv, h_tol, s_tol, v_tol)
        c2_low, c2_up = make_range(color2_hsv, h_tol, s_tol, v_tol)

        mask_target    = cv2.inRange(hsv_frame, c1_low, c1_up)
        mask_bar       = cv2.inRange(hsv_frame, c2_low, c2_up)
        target_dilated = cv2.dilate(mask_target, np.ones((5,5), np.uint8), iterations=1)
        hit_mask       = cv2.bitwise_and(mask_bar, target_dilated)
        hit_count      = int(cv2.countNonZero(hit_mask))

        combined = np.zeros((*mask_target.shape, 3), dtype=np.uint8)
        combined[mask_target > 0] = (0,   200, 80)
        combined[mask_bar    > 0] = (80,  140, 255)
        combined[hit_mask    > 0] = (255, 80,  40)

        with debug_data["lock"]:
            debug_data.update({"frame": bgr, "mask1": mask_target,
                               "mask2": mask_bar, "overlap": hit_mask,
                               "combined": combined, "overlap_count": hit_count})

        threshold = max(1, int(slider_threshold.get()))
        if hit_count >= threshold:
            now      = time.time()
            cooldown = float(slider_cooldown.get()) / 1000.0
            if now - last_click > cooldown:
                try:
                    pyautogui.click()
                    last_click = now
                    root.after(0, flash_click_indicator)
                    print(f"[CLICK] hit={hit_count}px  thr={threshold}  t={time.strftime('%H:%M:%S')}")
                except Exception as ex:
                    print(f"[CLICK ERROR] {ex}")

        time.sleep(0.001)

# ===========================
# DEBUG WINDOW
# ===========================
debug_win    = None
debug_panels = {}
lbl_ovl_count = None
lbl_hsv_info  = None

def open_debug_window():
    global debug_win, lbl_ovl_count, lbl_hsv_info
    if debug_win and debug_win.winfo_exists():
        debug_win.lift(); return

    debug_win = tk.Toplevel(root)
    debug_win.title("🔍 Debug — Color Filter Preview")
    debug_win.configure(bg="#0d0d1a")
    debug_win.attributes('-topmost', True)
    debug_win.resizable(False, False)

    PANEL_D = "#1a1a2e"
    specs = [
        ("Original",                         "frame",    "#e0e0f0"),
        ("Mask TARGET (hijau)",               "mask1",    "#00ff88"),
        ("Mask BAR (biru)",                   "mask2",    "#6699ff"),
        ("COMBINED — oranye = HIT → klik",   "combined", "#ff8844"),
    ]
    for idx, (title, key, col) in enumerate(specs):
        r, c = divmod(idx, 2)
        cell = tk.Frame(debug_win, bg=PANEL_D, padx=3, pady=3)
        cell.grid(row=r, column=c, padx=4, pady=4)
        tk.Label(cell, text=title, bg=PANEL_D, fg=col,
                 font=('Consolas', 8, 'bold')).pack()
        lbl = tk.Label(cell, bg="#080810", width=DEBUG_W, height=DEBUG_H)
        lbl.pack()
        debug_panels[key] = lbl

    info = tk.Frame(debug_win, bg="#10102a", padx=8, pady=5)
    info.grid(row=2, column=0, columnspan=2, sticky='ew', padx=4, pady=(0,4))
    lbl_ovl_count = tk.Label(info, text="Hit: — px", bg="#10102a",
                              fg="#00ff88", font=('Consolas', 10, 'bold'))
    lbl_ovl_count.pack(side='left')
    lbl_hsv_info = tk.Label(info, text="", bg="#10102a",
                             fg="#8888cc", font=('Consolas', 7))
    lbl_hsv_info.pack(side='left', padx=12)

    schedule_debug_update()

def schedule_debug_update():
    if debug_win and debug_win.winfo_exists():
        update_debug_panels()
        debug_win.after(80, schedule_debug_update)

def make_colored_mask(mask, rgb):
    out = np.zeros((*mask.shape, 3), dtype=np.uint8)
    out[mask >  0] = rgb
    out[mask == 0] = (12, 12, 22)
    return out

def fit_to_panel(img):
    h, w = img.shape[:2]
    if h == 0 or w == 0:
        blank = np.full((DEBUG_H, DEBUG_W, 3), (20,20,35), dtype=np.uint8)
        return blank
    scale   = min(DEBUG_W/w, DEBUG_H/h)
    nw, nh  = max(1,int(w*scale)), max(1,int(h*scale))
    resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_NEAREST)
    canvas  = np.full((DEBUG_H, DEBUG_W, 3), (15,15,28), dtype=np.uint8)
    y0, x0  = (DEBUG_H-nh)//2, (DEBUG_W-nw)//2
    canvas[y0:y0+nh, x0:x0+nw] = resized
    return canvas

def update_debug_panels():
    if not (debug_win and debug_win.winfo_exists()): return
    if lbl_ovl_count is None: return

    with debug_data["lock"]:
        frame    = debug_data.get("frame")
        mask1    = debug_data.get("mask1")
        mask2    = debug_data.get("mask2")
        combined = debug_data.get("combined")
        ov_cnt   = debug_data.get("overlap_count", 0)

    thr = max(1, int(slider_threshold.get()))
    dot = "🟢" if ov_cnt >= thr else "🔴"
    lbl_ovl_count.config(
        text=f"{dot}  Hit: {ov_cnt} px  (threshold: {thr})",
        fg="#00ff88" if ov_cnt >= thr else "#ff5555")

    parts = []
    if color1_hsv is not None:
        parts.append(f"C1 H={color1_hsv[0]} S={color1_hsv[1]} V={color1_hsv[2]}")
    if color2_hsv is not None:
        parts.append(f"C2 H={color2_hsv[0]} S={color2_hsv[1]} V={color2_hsv[2]}")
    lbl_hsv_info.config(text="  |  ".join(parts))

    def show(key, img_rgb):
        if key not in debug_panels: return
        photo = ImageTk.PhotoImage(Image.fromarray(fit_to_panel(img_rgb)))
        debug_panels[key].config(image=photo)
        debug_panels[key].image = photo

    nd = np.full((4,4,3),(20,20,35), dtype=np.uint8)
    show("frame",    cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame is not None else nd)
    show("mask1",    make_colored_mask(mask1,  (0,220,100)) if mask1 is not None else nd)
    show("mask2",    make_colored_mask(mask2,  (80,140,255)) if mask2 is not None else nd)
    show("combined", combined if combined is not None else nd)

# ===========================
# FLASH / STATUS
# ===========================
def flash_click_indicator():
    click_count[0] += 1
    lbl_click_count.config(text=f"Clicks: {click_count[0]}")
    status_dot.config(bg="#00ff66")
    root.after(150, lambda: status_dot.config(bg="#00aa00") if running else None)

def update_status_indicator():
    ready = region is not None and color1_hsv is not None and color2_hsv is not None
    if ready:
        lbl_ready.config(text="✓  Siap — tekan F5 atau Start", fg="#00cc44")
    else:
        parts = (["area"] if region is None else []) + \
                (["color1"] if color1_hsv is None else []) + \
                (["color2"] if color2_hsv is None else [])
        lbl_ready.config(text=f"⚠  Belum: {', '.join(parts)}", fg="#ffaa00")

# ===========================
# TOGGLE / RESET
# ===========================
def toggle(_event=None):
    global running
    if color1_hsv is None or color2_hsv is None or region is None:
        lbl_ready.config(text="⚠  Set area + kedua warna dulu!", fg="red")
        return
    running = not running
    if running:
        status.config(text="● RUNNING", fg="#00ff66")
        status_dot.config(bg="#00aa00")
        btn_start.config(text="⏹  Stop  [F5]")
    else:
        status.config(text="○ IDLE", fg="#888888")
        status_dot.config(bg="#444444")
        btn_start.config(text="▶  Start  [F5]")

def reset_all():
    global region, color1_hsv, color2_hsv, running
    running = False
    region = color1_hsv = color2_hsv = None
    click_count[0] = 0
    lbl_area.config(text="  belum dipilih")
    lbl_color1.config(text="  Color 1 (Target): belum dipilih", bg=PANEL2, fg=MUTED)
    lbl_color2.config(text="  Color 2 (Bar): belum dipilih",    bg=PANEL2, fg=MUTED)
    lbl_click_count.config(text="Clicks: 0")
    status.config(text="○ IDLE", fg="#888888")
    status_dot.config(bg="#444444")
    btn_start.config(text="▶  Start  [F5]")
    update_status_indicator()

# ===========================
# GUI
# ===========================
DARK   = "#0d0d1a"
PANEL  = "#1a1a2e"
PANEL2 = "#141428"
ACCENT = "#7c3aed"
TEXT   = "#dde0f0"
MUTED  = "#55557a"
GREEN  = "#00cc66"

root = tk.Tk()
root.title("AutoClick Macro")
root.configure(bg=DARK)
root.resizable(False, False)
root.attributes('-topmost', True)

style = ttk.Style()
style.theme_use('clam')
style.configure('TButton', background=ACCENT, foreground=TEXT,
                borderwidth=0, focusthickness=0,
                font=('Consolas', 9, 'bold'), padding=6)
style.map('TButton', background=[('active','#6020c0'),('pressed','#4a1a99')])
style.configure('TScale', background=PANEL,
                troughcolor='#252545', sliderthickness=12)

def section(parent, title):
    f = tk.Frame(parent, bg=PANEL, padx=10, pady=6)
    f.pack(fill='x', padx=8, pady=3)
    tk.Label(f, text=title, bg=PANEL, fg=ACCENT,
             font=('Consolas', 8, 'bold')).pack(anchor='w')
    tk.Frame(f, bg="#2a2a55", height=1).pack(fill='x', pady=(2,5))
    return f

def make_slider_group(parent, configs):
    inner = tk.Frame(parent, bg=PANEL)
    inner.pack(fill='x')
    inner.grid_columnconfigure(1, weight=1)
    sliders = []
    for row, (label, from_, to, default) in enumerate(configs):
        tk.Label(inner, text=label, bg=PANEL, fg=TEXT,
                 font=('Consolas', 8), width=20, anchor='w'
                 ).grid(row=row, column=0, sticky='w', pady=1)
        s = ttk.Scale(inner, from_=from_, to=to, orient='horizontal', length=140)
        s.set(default)
        s.grid(row=row, column=1, padx=4, sticky='ew')
        vl = tk.Label(inner, text=str(default), bg=PANEL, fg="#aaaacc",
                      font=('Consolas', 8), width=5)
        vl.grid(row=row, column=2)
        s.config(command=lambda v, l=vl: l.config(text=str(int(float(v)))))
        sliders.append(s)
    return sliders

# ── Header ──────────────────────────────────
hdr = tk.Frame(root, bg=DARK, pady=7)
hdr.pack(fill='x')
tk.Label(hdr, text="⚡ AutoClick Macro", bg=DARK, fg=TEXT,
         font=('Consolas', 12, 'bold')).pack(side='left', padx=12)
status_dot = tk.Label(hdr, text="  ", bg="#333344", width=2)
status_dot.pack(side='right', padx=12)
status = tk.Label(hdr, text="○ IDLE", bg=DARK, fg=MUTED, font=('Consolas', 9))
status.pack(side='right')

# ── 1. Area ─────────────────────────────────
f_area = section(root, "1 ▸ SCAN AREA")
lbl_area = tk.Label(f_area, text="  belum dipilih",
                    bg=PANEL2, fg=MUTED, font=('Consolas', 8),
                    anchor='w', padx=4, pady=2)
lbl_area.pack(fill='x', pady=(0,4))
ttk.Button(f_area, text="📐  Pilih Area", command=select_area).pack(anchor='w')

# ── 2. Colors ───────────────────────────────
f_col = section(root, "2 ▸ PILIH WARNA")
lbl_color1 = tk.Label(f_col, text="  Color 1 (Target): belum dipilih",
                       bg=PANEL2, fg=MUTED, font=('Consolas', 8),
                       anchor='w', padx=4, pady=2)
lbl_color1.pack(fill='x', pady=(0,2))
ttk.Button(f_col, text="🎯  Pick Color 1 — TARGET (zona diam)",
           command=lambda: pick_color("color1")).pack(anchor='w', pady=(0,5))

lbl_color2 = tk.Label(f_col, text="  Color 2 (Bar): belum dipilih",
                       bg=PANEL2, fg=MUTED, font=('Consolas', 8),
                       anchor='w', padx=4, pady=2)
lbl_color2.pack(fill='x', pady=(0,2))
ttk.Button(f_col, text="🔵  Pick Color 2 — BAR (yang bergerak)",
           command=lambda: pick_color("color2")).pack(anchor='w')

# ── 3. Tolerance ────────────────────────────
f_tol = section(root, "3 ▸ TOLERANSI WARNA")
slider_h, slider_s, slider_v = make_slider_group(f_tol, [
    ("Hue  (±):", 1,  60, 10),
    ("Sat  (±):", 1, 120, 80),
    ("Val  (±):", 1, 120, 80),
])

# ── 4. Detection ────────────────────────────
f_det = section(root, "4 ▸ DETEKSI")
slider_threshold, slider_cooldown = make_slider_group(f_det, [
    ("Min overlap (px):", 1,   500,  5),
    ("Cooldown   (ms):", 50, 2000, 120),
])

# ── 5. Save / Load ──────────────────────────
f_save = section(root, "5 ▸ SIMPAN / MUAT CONFIG")
save_row = tk.Frame(f_save, bg=PANEL)
save_row.pack(fill='x')
ttk.Button(save_row, text="💾  Save Config",
           command=save_config).pack(side='left', padx=(0,4))
ttk.Button(save_row, text="📂  Load Config",
           command=load_config).pack(side='left')
lbl_save_status = tk.Label(f_save, text="", bg=PANEL, fg="#00cc66",
                            font=('Consolas', 8))
lbl_save_status.pack(anchor='w', pady=(4,0))

# ── 6. Control ──────────────────────────────
f_ctrl = section(root, "6 ▸ KONTROL")
lbl_ready = tk.Label(f_ctrl, text="⚠  Belum: area, color1, color2",
                      bg=PANEL, fg="#ffaa00", font=('Consolas', 7))
lbl_ready.pack(anchor='w', pady=(0,3))

lbl_click_count = tk.Label(f_ctrl, text="Clicks: 0",
                             bg=PANEL, fg=GREEN, font=('Consolas', 9, 'bold'))
lbl_click_count.pack(anchor='w', pady=(0,5))

btn_row = tk.Frame(f_ctrl, bg=PANEL)
btn_row.pack(fill='x')
btn_start = ttk.Button(btn_row, text="▶  Start  [F5]", command=toggle)
btn_start.pack(side='left', padx=(0,4))
ttk.Button(btn_row, text="🔍  Debug [F6]",
           command=open_debug_window).pack(side='left', padx=(0,4))
ttk.Button(btn_row, text="🔄  Reset",
           command=reset_all).pack(side='left')

# ── Hotkey legend ───────────────────────────
hotkey_row = tk.Frame(root, bg=DARK)
hotkey_row.pack(fill='x', padx=8, pady=(2,0))
for key, desc in [("F5","Start/Stop"), ("F6","Debug View"),
                  ("F7","Save Config"), ("F8","Load Config")]:
    tk.Label(hotkey_row,
             text=f" {key} ", bg="#252545", fg="#aaaaee",
             font=('Consolas', 7, 'bold'), relief='flat', padx=3).pack(side='left', padx=2)
    tk.Label(hotkey_row, text=desc+"  ", bg=DARK, fg=MUTED,
             font=('Consolas', 7)).pack(side='left')

tk.Label(root, text="💡 Mouse pojok kiri atas = failsafe stop",
         bg=DARK, fg="#252540", font=('Consolas', 7)).pack(pady=(4,6))

# ===========================
# GLOBAL HOTKEYS (keyboard lib)
# ===========================
def _safe(fn):
    """Run tkinter call from keyboard thread via root.after."""
    return lambda: root.after(0, fn)

keyboard.add_hotkey('f5', _safe(toggle))
keyboard.add_hotkey('f6', _safe(open_debug_window))
keyboard.add_hotkey('f7', _safe(save_config))
keyboard.add_hotkey('f8', _safe(load_config))

# ===========================
# START + AUTO-LOAD
# ===========================
t = threading.Thread(target=detect_loop, daemon=True)
t.start()

# Auto-load config on startup if it exists
root.after(200, lambda: load_config() if os.path.exists(CONFIG_FILE) else None)

root.mainloop()

# Cleanup hotkeys on exit
keyboard.unhook_all()