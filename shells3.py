"""
Shells Macro — Advanced Color-Based Auto-Click Macro for Roblox
================================================================
A high-performance screen macro that detects color overlap between a target zone
and a moving bar indicator, then triggers precise clicks with configurable timing.

Features:
  - Multi-profile configuration system
  - Advanced HSV color detection with per-channel tolerance
  - Real-time debug visualization with performance metrics
  - Anti-detection: randomized click delays and humanized mouse movement
  - Click statistics and session logging
  - Global hotkeys with customizable bindings
  - Auto-save/load configuration profiles

Author: Vadeyourgh
License: MIT
"""

import cv2
import numpy as np
import pyautogui
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from PIL import Image, ImageTk
import time
import mss
import threading
import json
import os
import sys
import random
import logging
from datetime import datetime
from dataclasses import dataclass, asdict
from typing import Optional, Tuple, Dict, List

try:
    import keyboard
except ImportError:
    print("[ERROR] 'keyboard' module not found. Install with: pip install keyboard")
    sys.exit(1)

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.0

# ═══════════════════════════════════════════════════════════════
# LOGGING SETUP
# ═══════════════════════════════════════════════════════════════
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(
            os.path.join(LOG_DIR, f"session_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
        ),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("ShellsMacro")


# ═══════════════════════════════════════════════════════════════
# DATA CLASSES
# ═══════════════════════════════════════════════════════════════
@dataclass
class MacroProfile:
    """Stores a complete macro configuration profile."""
    name: str = "Default"
    region: Optional[Dict] = None
    color1_hsv: Optional[List[int]] = None
    color2_hsv: Optional[List[int]] = None
    hue_tol: int = 10
    sat_tol: int = 80
    val_tol: int = 80
    threshold: int = 5
    cooldown_ms: int = 120
    # Advanced settings
    humanize_clicks: bool = True
    random_delay_min: int = 10
    random_delay_max: int = 50
    click_offset_radius: int = 3
    multi_click: int = 1
    detection_fps_limit: int = 120


@dataclass
class SessionStats:
    """Tracks statistics for the current session."""
    total_clicks: int = 0
    session_start: float = 0.0
    last_click_time: float = 0.0
    avg_response_ms: float = 0.0
    total_detections: int = 0
    miss_count: int = 0
    hit_count: int = 0
    peak_overlap_px: int = 0

    def reset(self):
        self.__init__()
        self.session_start = time.time()

    @property
    def session_duration(self) -> float:
        return time.time() - self.session_start if self.session_start else 0.0

    @property
    def clicks_per_minute(self) -> float:
        dur = self.session_duration
        return (self.total_clicks / dur * 60) if dur > 0 else 0.0

    @property
    def accuracy(self) -> float:
        total = self.hit_count + self.miss_count
        return (self.hit_count / total * 100) if total > 0 else 0.0


# ═══════════════════════════════════════════════════════════════
# CONFIGURATION MANAGER
# ═══════════════════════════════════════════════════════════════
class ConfigManager:
    """Handles saving/loading multiple profiles."""

    CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles")

    def __init__(self):
        os.makedirs(self.CONFIG_DIR, exist_ok=True)
        self.profiles: Dict[str, MacroProfile] = {}
        self._load_all_profiles()

    def _load_all_profiles(self):
        for fname in os.listdir(self.CONFIG_DIR):
            if fname.endswith(".json"):
                path = os.path.join(self.CONFIG_DIR, fname)
                try:
                    with open(path, "r") as f:
                        data = json.load(f)
                    profile = MacroProfile(**data)
                    self.profiles[profile.name] = profile
                except Exception as e:
                    logger.warning(f"Failed to load profile '{fname}': {e}")

        if not self.profiles:
            self.profiles["Default"] = MacroProfile()

    def save_profile(self, profile: MacroProfile) -> bool:
        try:
            path = os.path.join(self.CONFIG_DIR, f"{profile.name}.json")
            with open(path, "w") as f:
                json.dump(asdict(profile), f, indent=2)
            self.profiles[profile.name] = profile
            logger.info(f"Profile '{profile.name}' saved successfully.")
            return True
        except Exception as e:
            logger.error(f"Failed to save profile '{profile.name}': {e}")
            return False

    def delete_profile(self, name: str) -> bool:
        if name == "Default":
            return False
        path = os.path.join(self.CONFIG_DIR, f"{name}.json")
        try:
            if os.path.exists(path):
                os.remove(path)
            self.profiles.pop(name, None)
            return True
        except Exception as e:
            logger.error(f"Failed to delete profile '{name}': {e}")
            return False

    def get_profile_names(self) -> List[str]:
        return list(self.profiles.keys())


# ═══════════════════════════════════════════════════════════════
# DETECTION ENGINE
# ═══════════════════════════════════════════════════════════════
class DetectionEngine:
    """High-performance color overlap detection engine."""

    def __init__(self):
        self.running = False
        self.profile: Optional[MacroProfile] = None
        self.stats = SessionStats()
        self.last_click_time = 0.0
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._sct = None

        # Debug data shared with GUI
        self.debug_data = {
            "frame": None,
            "mask_target": None,
            "mask_bar": None,
            "combined": None,
            "overlap_count": 0,
            "fps": 0.0,
            "lock": threading.Lock()
        }

    def start(self, profile: MacroProfile):
        if self.running:
            return
        self.profile = profile
        self.running = True
        self.stats.reset()
        self._thread = threading.Thread(target=self._detection_loop, daemon=True)
        self._thread.start()
        logger.info("Detection engine started.")

    def stop(self):
        self.running = False
        logger.info(
            f"Detection engine stopped. "
            f"Clicks: {self.stats.total_clicks} | "
            f"Duration: {self.stats.session_duration:.1f}s | "
            f"CPM: {self.stats.clicks_per_minute:.1f}"
        )

    def _make_hsv_range(self, hsv: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Create HSV range with per-channel tolerance."""
        p = self.profile
        lower = np.array([
            max(0, int(hsv[0]) - p.hue_tol),
            max(0, int(hsv[1]) - p.sat_tol),
            max(0, int(hsv[2]) - p.val_tol)
        ])
        upper = np.array([
            min(180, int(hsv[0]) + p.hue_tol),
            min(255, int(hsv[1]) + p.sat_tol),
            min(255, int(hsv[2]) + p.val_tol)
        ])
        return lower, upper

    def _humanized_click(self):
        """Perform a click with optional humanization (randomized delay + offset)."""
        p = self.profile

        if p.humanize_clicks:
            # Random micro-delay before clicking
            delay = random.uniform(p.random_delay_min / 1000.0, p.random_delay_max / 1000.0)
            time.sleep(delay)

            # Small random offset from current position
            if p.click_offset_radius > 0:
                ox = random.randint(-p.click_offset_radius, p.click_offset_radius)
                oy = random.randint(-p.click_offset_radius, p.click_offset_radius)
                x, y = pyautogui.position()
                pyautogui.click(x + ox, y + oy)
            else:
                pyautogui.click()
        else:
            pyautogui.click()

        # Multi-click support
        for _ in range(p.multi_click - 1):
            time.sleep(random.uniform(0.02, 0.06))
            pyautogui.click()

    def _detection_loop(self):
        """Main detection loop running in a background thread."""
        sct = mss.mss()
        frame_times = []
        kernel = np.ones((5, 5), np.uint8)

        while self.running:
            p = self.profile
            if p is None or p.region is None or p.color1_hsv is None or p.color2_hsv is None:
                time.sleep(0.01)
                continue

            region = p.region
            if region['width'] < 5 or region['height'] < 5:
                time.sleep(0.01)
                continue

            loop_start = time.perf_counter()

            try:
                img = np.array(sct.grab(region))
            except Exception as e:
                logger.debug(f"Screen grab error: {e}")
                time.sleep(0.05)
                continue

            bgr = img[:, :, :3].copy()
            hsv_frame = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

            # Create masks
            c1_hsv = np.array(p.color1_hsv, dtype=np.uint8)
            c2_hsv = np.array(p.color2_hsv, dtype=np.uint8)

            c1_low, c1_up = self._make_hsv_range(c1_hsv)
            c2_low, c2_up = self._make_hsv_range(c2_hsv)

            mask_target = cv2.inRange(hsv_frame, c1_low, c1_up)
            mask_bar = cv2.inRange(hsv_frame, c2_low, c2_up)

            # Dilate target for overlap detection
            target_dilated = cv2.dilate(mask_target, kernel, iterations=1)
            hit_mask = cv2.bitwise_and(mask_bar, target_dilated)
            hit_count = int(cv2.countNonZero(hit_mask))

            # Update peak
            if hit_count > self.stats.peak_overlap_px:
                self.stats.peak_overlap_px = hit_count

            # Build combined visualization
            combined = np.zeros((*mask_target.shape, 3), dtype=np.uint8)
            combined[mask_target > 0] = (0, 200, 80)    # Green = target
            combined[mask_bar > 0] = (80, 140, 255)     # Blue = bar
            combined[hit_mask > 0] = (255, 80, 40)      # Orange = hit/overlap

            # Calculate FPS
            frame_times.append(time.perf_counter())
            if len(frame_times) > 30:
                frame_times = frame_times[-30:]
            fps = len(frame_times) / (frame_times[-1] - frame_times[0]) if len(frame_times) > 1 else 0

            # Update debug data
            with self.debug_data["lock"]:
                self.debug_data.update({
                    "frame": bgr,
                    "mask_target": mask_target,
                    "mask_bar": mask_bar,
                    "combined": combined,
                    "overlap_count": hit_count,
                    "fps": fps
                })

            # Check threshold and click
            self.stats.total_detections += 1
            threshold = max(1, p.threshold)

            if hit_count >= threshold:
                self.stats.hit_count += 1
                now = time.time()
                cooldown = p.cooldown_ms / 1000.0

                if now - self.last_click_time > cooldown:
                    try:
                        self._humanized_click()
                        self.last_click_time = now
                        self.stats.total_clicks += 1
                        self.stats.last_click_time = now

                        # Calculate response time
                        response_ms = (time.perf_counter() - loop_start) * 1000
                        self.stats.avg_response_ms = (
                            (self.stats.avg_response_ms * (self.stats.total_clicks - 1) + response_ms)
                            / self.stats.total_clicks
                        )

                        logger.debug(
                            f"[CLICK] overlap={hit_count}px threshold={threshold} "
                            f"response={response_ms:.1f}ms"
                        )
                    except Exception as e:
                        logger.error(f"Click error: {e}")
            else:
                self.stats.miss_count += 1

            # FPS limiter
            elapsed = time.perf_counter() - loop_start
            target_frame_time = 1.0 / p.detection_fps_limit
            if elapsed < target_frame_time:
                time.sleep(target_frame_time - elapsed)




# ═══════════════════════════════════════════════════════════════
# MAIN APPLICATION GUI
# ═══════════════════════════════════════════════════════════════
class MacroApp:
    """Main application window with all controls and visualization."""

    # Theme colors
    DARK = "#0d0d1a"
    PANEL = "#1a1a2e"
    PANEL2 = "#141428"
    ACCENT = "#7c3aed"
    ACCENT_HOVER = "#6020c0"
    TEXT = "#dde0f0"
    MUTED = "#55557a"
    GREEN = "#00cc66"
    RED = "#ff5555"
    ORANGE = "#ffaa00"
    CYAN = "#00d4ff"

    DEBUG_W = 300
    DEBUG_H = 100

    def __init__(self):
        self.engine = DetectionEngine()
        self.config_mgr = ConfigManager()
        self.current_profile = list(self.config_mgr.profiles.values())[0]

        self._build_root()
        self._build_styles()
        self._build_header()
        self._build_area_section()
        self._build_color_section()
        self._build_tolerance_section()
        self._build_detection_section()
        self._build_advanced_section()
        self._build_profile_section()
        self._build_control_section()
        self._build_stats_bar()
        self._build_hotkey_legend()

        self._register_hotkeys()
        self._load_profile_to_gui(self.current_profile)
        self._update_status_indicator()
        self._start_stats_updater()

        logger.info("Shells Macro initialized successfully.")

    def _build_root(self):
        self.root = tk.Tk()
        self.root.title("Shells Macro — Advanced Auto-Click")
        self.root.configure(bg=self.DARK)
        self.root.resizable(False, False)
        self.root.attributes('-topmost', True)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TButton', background=self.ACCENT, foreground=self.TEXT,
                        borderwidth=0, focusthickness=0,
                        font=('Consolas', 9, 'bold'), padding=6)
        style.map('TButton', background=[
            ('active', self.ACCENT_HOVER), ('pressed', '#4a1a99')])
        style.configure('TScale', background=self.PANEL,
                        troughcolor='#252545', sliderthickness=12)
        style.configure('Green.TButton', background=self.GREEN)
        style.map('Green.TButton', background=[('active', '#00aa44')])
        style.configure('Red.TButton', background=self.RED)
        style.map('Red.TButton', background=[('active', '#cc3333')])

    def _section(self, parent, title, collapsed=False):
        f = tk.Frame(parent, bg=self.PANEL, padx=10, pady=6)
        f.pack(fill='x', padx=8, pady=3)
        tk.Label(f, text=title, bg=self.PANEL, fg=self.ACCENT,
                 font=('Consolas', 9, 'bold')).pack(anchor='w')
        tk.Frame(f, bg="#2a2a55", height=1).pack(fill='x', pady=(2, 5))
        return f

    def _make_slider(self, parent, label, from_, to, default):
        inner = tk.Frame(parent, bg=self.PANEL)
        inner.pack(fill='x', pady=1)
        inner.grid_columnconfigure(1, weight=1)

        tk.Label(inner, text=label, bg=self.PANEL, fg=self.TEXT,
                 font=('Consolas', 8), width=22, anchor='w'
                 ).grid(row=0, column=0, sticky='w')

        slider = ttk.Scale(inner, from_=from_, to=to, orient='horizontal', length=140)
        slider.set(default)
        slider.grid(row=0, column=1, padx=4, sticky='ew')

        val_lbl = tk.Label(inner, text=str(default), bg=self.PANEL, fg="#aaaacc",
                           font=('Consolas', 8), width=5)
        val_lbl.grid(row=0, column=2)
        slider.config(command=lambda v, l=val_lbl: l.config(text=str(int(float(v)))))
        return slider



    # ── Header ──────────────────────────────────────────────────
    def _build_header(self):
        hdr = tk.Frame(self.root, bg=self.DARK, pady=7)
        hdr.pack(fill='x')
        tk.Label(hdr, text="⚡ Shells Macro", bg=self.DARK, fg=self.TEXT,
                 font=('Consolas', 13, 'bold')).pack(side='left', padx=12)

        self.status_dot = tk.Label(hdr, text="  ", bg="#333344", width=2)
        self.status_dot.pack(side='right', padx=12)
        self.lbl_status = tk.Label(hdr, text="● IDLE", bg=self.DARK,
                                   fg=self.MUTED, font=('Consolas', 9))
        self.lbl_status.pack(side='right')

    # ── 1. Scan Area ────────────────────────────────────────────
    def _build_area_section(self):
        f = self._section(self.root, "1 ▸ SCAN AREA")
        self.lbl_area = tk.Label(f, text="  Not selected",
                                 bg=self.PANEL2, fg=self.MUTED,
                                 font=('Consolas', 8), anchor='w', padx=4, pady=2)
        self.lbl_area.pack(fill='x', pady=(0, 4))
        ttk.Button(f, text="📐  Select Area", command=self._select_area).pack(anchor='w')

    # ── 2. Colors ───────────────────────────────────────────────
    def _build_color_section(self):
        f = self._section(self.root, "2 ▸ COLOR PICKING")

        self.lbl_color1 = tk.Label(f, text="  Color 1 (Target): not set",
                                   bg=self.PANEL2, fg=self.MUTED,
                                   font=('Consolas', 8), anchor='w', padx=4, pady=2)
        self.lbl_color1.pack(fill='x', pady=(0, 2))
        ttk.Button(f, text="🎯  Pick Color 1 — TARGET (stationary zone)",
                   command=lambda: self._pick_color("color1")).pack(anchor='w', pady=(0, 5))

        self.lbl_color2 = tk.Label(f, text="  Color 2 (Bar): not set",
                                   bg=self.PANEL2, fg=self.MUTED,
                                   font=('Consolas', 8), anchor='w', padx=4, pady=2)
        self.lbl_color2.pack(fill='x', pady=(0, 2))
        ttk.Button(f, text="🔵  Pick Color 2 — BAR (moving indicator)",
                   command=lambda: self._pick_color("color2")).pack(anchor='w')

    # ── 3. Tolerance ────────────────────────────────────────────
    def _build_tolerance_section(self):
        f = self._section(self.root, "3 ▸ COLOR TOLERANCE")
        self.slider_h = self._make_slider(f, "Hue Tolerance (±):", 1, 60, 10)
        self.slider_s = self._make_slider(f, "Saturation Tol. (±):", 1, 120, 80)
        self.slider_v = self._make_slider(f, "Value Tol. (±):", 1, 120, 80)

    # ── 4. Detection ────────────────────────────────────────────
    def _build_detection_section(self):
        f = self._section(self.root, "4 ▸ DETECTION SETTINGS")
        self.slider_threshold = self._make_slider(f, "Min Overlap (px):", 1, 500, 5)
        self.slider_cooldown = self._make_slider(f, "Cooldown (ms):", 50, 2000, 120)
        self.slider_fps = self._make_slider(f, "Detection FPS Limit:", 30, 500, 120)

    # ── 5. Advanced ─────────────────────────────────────────────
    def _build_advanced_section(self):
        f = self._section(self.root, "5 ▸ ADVANCED (Anti-Detection)")

        self.var_humanize = tk.BooleanVar(value=True)
        cb = tk.Checkbutton(f, text="Humanize Clicks (random delay + offset)",
                            variable=self.var_humanize, bg=self.PANEL,
                            fg=self.TEXT, selectcolor=self.PANEL2,
                            activebackground=self.PANEL, activeforeground=self.TEXT,
                            font=('Consolas', 8))
        cb.pack(anchor='w')

        self.slider_rand_min = self._make_slider(f, "Random Delay Min (ms):", 0, 200, 10)
        self.slider_rand_max = self._make_slider(f, "Random Delay Max (ms):", 0, 500, 50)
        self.slider_offset = self._make_slider(f, "Click Offset Radius (px):", 0, 20, 3)
        self.slider_multi = self._make_slider(f, "Multi-Click Count:", 1, 5, 1)



    # ── 6. Profiles ─────────────────────────────────────────────
    def _build_profile_section(self):
        f = self._section(self.root, "6 ▸ PROFILES")

        row = tk.Frame(f, bg=self.PANEL)
        row.pack(fill='x', pady=(0, 4))

        tk.Label(row, text="Active:", bg=self.PANEL, fg=self.TEXT,
                 font=('Consolas', 8)).pack(side='left')

        self.profile_var = tk.StringVar(value=self.current_profile.name)
        self.profile_combo = ttk.Combobox(row, textvariable=self.profile_var,
                                          values=self.config_mgr.get_profile_names(),
                                          state='readonly', width=16)
        self.profile_combo.pack(side='left', padx=6)
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_change)

        btn_row = tk.Frame(f, bg=self.PANEL)
        btn_row.pack(fill='x')
        ttk.Button(btn_row, text="💾 Save", command=self._save_profile).pack(side='left', padx=(0, 4))
        ttk.Button(btn_row, text="📂 Load", command=self._load_selected_profile).pack(side='left', padx=(0, 4))
        ttk.Button(btn_row, text="➕ New", command=self._new_profile).pack(side='left', padx=(0, 4))
        ttk.Button(btn_row, text="🗑 Delete", command=self._delete_profile).pack(side='left')

        self.lbl_save_status = tk.Label(f, text="", bg=self.PANEL, fg=self.GREEN,
                                        font=('Consolas', 8))
        self.lbl_save_status.pack(anchor='w', pady=(4, 0))

    # ── 7. Control ──────────────────────────────────────────────
    def _build_control_section(self):
        f = self._section(self.root, "7 ▸ CONTROL")

        self.lbl_ready = tk.Label(f, text="⚠  Missing: area, color1, color2",
                                  bg=self.PANEL, fg=self.ORANGE,
                                  font=('Consolas', 8))
        self.lbl_ready.pack(anchor='w', pady=(0, 3))

        btn_row = tk.Frame(f, bg=self.PANEL)
        btn_row.pack(fill='x')
        self.btn_start = ttk.Button(btn_row, text="▶  Start  [F5]", command=self._toggle)
        self.btn_start.pack(side='left', padx=(0, 4))
        ttk.Button(btn_row, text="🔍 Debug [F6]",
                   command=self._open_debug_window).pack(side='left', padx=(0, 4))
        ttk.Button(btn_row, text="🔄 Reset", command=self._reset_all).pack(side='left')

    # ── Stats Bar ───────────────────────────────────────────────
    def _build_stats_bar(self):
        f = tk.Frame(self.root, bg="#10102a", padx=10, pady=4)
        f.pack(fill='x', padx=8, pady=(3, 2))

        self.lbl_clicks = tk.Label(f, text="Clicks: 0", bg="#10102a",
                                   fg=self.GREEN, font=('Consolas', 9, 'bold'))
        self.lbl_clicks.pack(side='left')

        self.lbl_cpm = tk.Label(f, text="CPM: 0.0", bg="#10102a",
                                fg=self.CYAN, font=('Consolas', 8))
        self.lbl_cpm.pack(side='left', padx=12)

        self.lbl_accuracy = tk.Label(f, text="Acc: 0%", bg="#10102a",
                                     fg=self.ORANGE, font=('Consolas', 8))
        self.lbl_accuracy.pack(side='left', padx=6)

        self.lbl_peak = tk.Label(f, text="Peak: 0px", bg="#10102a",
                                 fg=self.MUTED, font=('Consolas', 8))
        self.lbl_peak.pack(side='right')

    # ── Hotkey Legend ───────────────────────────────────────────
    def _build_hotkey_legend(self):
        row = tk.Frame(self.root, bg=self.DARK)
        row.pack(fill='x', padx=8, pady=(2, 0))
        hotkeys = [("F5", "Start/Stop"), ("F6", "Debug"), ("F7", "Save"), ("F8", "Load")]
        for key, desc in hotkeys:
            tk.Label(row, text=f" {key} ", bg="#252545", fg="#aaaaee",
                     font=('Consolas', 7, 'bold'), relief='flat', padx=3
                     ).pack(side='left', padx=2)
            tk.Label(row, text=desc + "  ", bg=self.DARK, fg=self.MUTED,
                     font=('Consolas', 7)).pack(side='left')

        tk.Label(self.root, text="💡 Move mouse to top-left corner = failsafe emergency stop",
                 bg=self.DARK, fg="#252540", font=('Consolas', 7)).pack(pady=(4, 6))



    # ═══════════════════════════════════════════════════════════
    # AREA SELECTION
    # ═══════════════════════════════════════════════════════════
    def _select_area(self):
        self.root.withdraw()
        time.sleep(0.15)

        overlay = tk.Toplevel()
        overlay.attributes('-fullscreen', True)
        overlay.attributes('-alpha', 0.3)
        overlay.config(bg='black')
        overlay.lift()
        overlay.focus_force()

        canvas = tk.Canvas(overlay, cursor="cross", bg="black")
        canvas.pack(fill=tk.BOTH, expand=True)
        start = [0, 0]
        rect_id = [None]
        text_id = [None]

        def down(e):
            start[0], start[1] = e.x, e.y
            if rect_id[0]:
                canvas.delete(rect_id[0])
            rect_id[0] = canvas.create_rectangle(
                e.x, e.y, e.x, e.y, outline='#ff4444', width=2)

        def move(e):
            if rect_id[0]:
                canvas.coords(rect_id[0], start[0], start[1], e.x, e.y)
            if text_id[0]:
                canvas.delete(text_id[0])
            text_id[0] = canvas.create_text(
                e.x + 8, e.y + 8,
                text=f"{abs(e.x - start[0])}x{abs(e.y - start[1])}",
                fill="white", font=('Consolas', 9), anchor='nw')

        def up(e):
            x1, y1 = start
            x2, y2 = e.x, e.y
            if abs(x2 - x1) < 5 or abs(y2 - y1) < 5:
                overlay.destroy()
                self.root.deiconify()
                return
            region = {
                "left": min(x1, x2), "top": min(y1, y2),
                "width": abs(x2 - x1), "height": abs(y2 - y1)
            }
            self.current_profile.region = region
            overlay.destroy()
            self.root.deiconify()
            self.lbl_area.config(
                text=f"  {region['width']}x{region['height']} px  @  ({region['left']}, {region['top']})")
            self._update_status_indicator()

        canvas.bind("<Button-1>", down)
        canvas.bind("<B1-Motion>", move)
        canvas.bind("<ButtonRelease-1>", up)
        overlay.bind("<Escape>", lambda e: (overlay.destroy(), self.root.deiconify()))

    # ═══════════════════════════════════════════════════════════
    # COLOR PICKING
    # ═══════════════════════════════════════════════════════════
    def _pick_color(self, mode):
        self.root.withdraw()

        overlay = tk.Toplevel()
        overlay.attributes('-fullscreen', True)
        overlay.attributes('-alpha', 0.01)
        overlay.config(bg='black')
        overlay.lift()
        overlay.focus_force()

        canvas = tk.Canvas(overlay, cursor="cross", bg="black")
        canvas.pack(fill=tk.BOTH, expand=True)

        def on_click(event):
            x, y = event.x_root, event.y_root
            with mss.mss() as s:
                captured = np.array(s.grab({
                    "top": max(0, y - 1), "left": max(0, x - 1),
                    "width": 3, "height": 3
                }))
            bgr = captured[:, :, :3]
            avg_bgr = bgr.reshape(-1, 3).mean(axis=0).astype(np.uint8)
            hsv = cv2.cvtColor(np.uint8([[avg_bgr]]), cv2.COLOR_BGR2HSV)[0][0]

            if mode == "color1":
                self.current_profile.color1_hsv = [int(hsv[0]), int(hsv[1]), int(hsv[2])]
                self._update_color_label(1, hsv)
            else:
                self.current_profile.color2_hsv = [int(hsv[0]), int(hsv[1]), int(hsv[2])]
                self._update_color_label(2, hsv)

            overlay.destroy()
            self.root.deiconify()
            self._update_status_indicator()

        overlay.bind("<Escape>", lambda e: (overlay.destroy(), self.root.deiconify()))
        canvas.bind("<Button-1>", on_click)

    def _update_color_label(self, num, hsv):
        bgr = cv2.cvtColor(np.uint8([[hsv]]), cv2.COLOR_HSV2BGR)[0][0]
        r, g, b = int(bgr[2]), int(bgr[1]), int(bgr[0])
        hex_c = "#{:02x}{:02x}{:02x}".format(r, g, b)
        bright = r * 0.299 + g * 0.587 + b * 0.114
        fg = "white" if bright < 140 else "black"
        if num == 1:
            self.lbl_color1.config(
                text=f"  TARGET  H={hsv[0]} S={hsv[1]} V={hsv[2]}  #{r:02x}{g:02x}{b:02x}",
                bg=hex_c, fg=fg)
        else:
            self.lbl_color2.config(
                text=f"  BAR     H={hsv[0]} S={hsv[1]} V={hsv[2]}  #{r:02x}{g:02x}{b:02x}",
                bg=hex_c, fg=fg)



    # ═══════════════════════════════════════════════════════════
    # PROFILE MANAGEMENT
    # ═══════════════════════════════════════════════════════════
    def _gui_to_profile(self) -> MacroProfile:
        """Read all GUI values into the current profile."""
        p = self.current_profile
        p.hue_tol = int(self.slider_h.get())
        p.sat_tol = int(self.slider_s.get())
        p.val_tol = int(self.slider_v.get())
        p.threshold = int(self.slider_threshold.get())
        p.cooldown_ms = int(self.slider_cooldown.get())
        p.detection_fps_limit = int(self.slider_fps.get())
        p.humanize_clicks = self.var_humanize.get()
        p.random_delay_min = int(self.slider_rand_min.get())
        p.random_delay_max = int(self.slider_rand_max.get())
        p.click_offset_radius = int(self.slider_offset.get())
        p.multi_click = int(self.slider_multi.get())
        return p

    def _load_profile_to_gui(self, profile: MacroProfile):
        """Load profile values into GUI widgets."""
        self.current_profile = profile
        self.profile_var.set(profile.name)

        # Region
        if profile.region:
            r = profile.region
            self.lbl_area.config(
                text=f"  {r['width']}x{r['height']} px  @  ({r['left']}, {r['top']})")
        else:
            self.lbl_area.config(text="  Not selected")

        # Colors
        if profile.color1_hsv:
            self._update_color_label(1, np.array(profile.color1_hsv, dtype=np.uint8))
        else:
            self.lbl_color1.config(text="  Color 1 (Target): not set",
                                   bg=self.PANEL2, fg=self.MUTED)
        if profile.color2_hsv:
            self._update_color_label(2, np.array(profile.color2_hsv, dtype=np.uint8))
        else:
            self.lbl_color2.config(text="  Color 2 (Bar): not set",
                                   bg=self.PANEL2, fg=self.MUTED)

        # Sliders
        self.slider_h.set(profile.hue_tol)
        self.slider_s.set(profile.sat_tol)
        self.slider_v.set(profile.val_tol)
        self.slider_threshold.set(profile.threshold)
        self.slider_cooldown.set(profile.cooldown_ms)
        self.slider_fps.set(profile.detection_fps_limit)
        self.var_humanize.set(profile.humanize_clicks)
        self.slider_rand_min.set(profile.random_delay_min)
        self.slider_rand_max.set(profile.random_delay_max)
        self.slider_offset.set(profile.click_offset_radius)
        self.slider_multi.set(profile.multi_click)

        self._update_status_indicator()

    def _save_profile(self):
        profile = self._gui_to_profile()
        if self.config_mgr.save_profile(profile):
            self.lbl_save_status.config(text="✓ Profile saved!", fg=self.GREEN)
            self._refresh_profile_list()
        else:
            self.lbl_save_status.config(text="✗ Save failed!", fg=self.RED)
        self.root.after(2500, lambda: self.lbl_save_status.config(text=""))

    def _load_selected_profile(self):
        name = self.profile_var.get()
        if name in self.config_mgr.profiles:
            self._load_profile_to_gui(self.config_mgr.profiles[name])
            self.lbl_save_status.config(text=f"✓ Loaded: {name}", fg=self.GREEN)
        else:
            self.lbl_save_status.config(text="✗ Profile not found", fg=self.RED)
        self.root.after(2500, lambda: self.lbl_save_status.config(text=""))

    def _new_profile(self):
        name = simpledialog.askstring("New Profile", "Enter profile name:",
                                      parent=self.root)
        if name and name.strip():
            new_profile = MacroProfile(name=name.strip())
            self.config_mgr.profiles[name.strip()] = new_profile
            self._refresh_profile_list()
            self._load_profile_to_gui(new_profile)
            self.lbl_save_status.config(text=f"✓ Created: {name.strip()}", fg=self.GREEN)
            self.root.after(2500, lambda: self.lbl_save_status.config(text=""))

    def _delete_profile(self):
        name = self.profile_var.get()
        if name == "Default":
            messagebox.showwarning("Warning", "Cannot delete the Default profile.")
            return
        if messagebox.askyesno("Confirm", f"Delete profile '{name}'?"):
            if self.config_mgr.delete_profile(name):
                self._refresh_profile_list()
                self._load_profile_to_gui(self.config_mgr.profiles["Default"])

    def _on_profile_change(self, event=None):
        name = self.profile_var.get()
        if name in self.config_mgr.profiles:
            self._load_profile_to_gui(self.config_mgr.profiles[name])

    def _refresh_profile_list(self):
        self.profile_combo['values'] = self.config_mgr.get_profile_names()



    # ═══════════════════════════════════════════════════════════
    # TOGGLE / RESET / STATUS
    # ═══════════════════════════════════════════════════════════
    def _toggle(self, _event=None):
        p = self.current_profile
        if p.color1_hsv is None or p.color2_hsv is None or p.region is None:
            self.lbl_ready.config(text="⚠  Set area + both colors first!", fg=self.RED)
            return

        if self.engine.running:
            self.engine.stop()
            self.lbl_status.config(text="● IDLE", fg=self.MUTED)
            self.status_dot.config(bg="#444444")
            self.btn_start.config(text="▶  Start  [F5]")
        else:
            profile = self._gui_to_profile()
            self.engine.start(profile)
            self.lbl_status.config(text="● RUNNING", fg="#00ff66")
            self.status_dot.config(bg="#00aa00")
            self.btn_start.config(text="⏹  Stop  [F5]")

    def _reset_all(self):
        self.engine.stop()
        self.current_profile = MacroProfile()
        self._load_profile_to_gui(self.current_profile)
        self.lbl_clicks.config(text="Clicks: 0")
        self.lbl_cpm.config(text="CPM: 0.0")
        self.lbl_accuracy.config(text="Acc: 0%")
        self.lbl_peak.config(text="Peak: 0px")
        self.lbl_status.config(text="● IDLE", fg=self.MUTED)
        self.status_dot.config(bg="#444444")
        self.btn_start.config(text="▶  Start  [F5]")

    def _update_status_indicator(self):
        p = self.current_profile
        ready = p.region is not None and p.color1_hsv is not None and p.color2_hsv is not None
        if ready:
            self.lbl_ready.config(text="✓  Ready — press F5 or click Start", fg=self.GREEN)
        else:
            missing = []
            if p.region is None:
                missing.append("area")
            if p.color1_hsv is None:
                missing.append("color1")
            if p.color2_hsv is None:
                missing.append("color2")
            self.lbl_ready.config(
                text=f"⚠  Missing: {', '.join(missing)}", fg=self.ORANGE)

    def _start_stats_updater(self):
        """Periodically update stats display."""
        if self.engine.running:
            s = self.engine.stats
            self.lbl_clicks.config(text=f"Clicks: {s.total_clicks}")
            self.lbl_cpm.config(text=f"CPM: {s.clicks_per_minute:.1f}")
            self.lbl_accuracy.config(text=f"Acc: {s.accuracy:.0f}%")
            self.lbl_peak.config(text=f"Peak: {s.peak_overlap_px}px")

            # Flash on click
            if s.last_click_time and time.time() - s.last_click_time < 0.2:
                self.status_dot.config(bg="#00ff66")
            elif self.engine.running:
                self.status_dot.config(bg="#00aa00")

        self.root.after(100, self._start_stats_updater)

    # ═══════════════════════════════════════════════════════════
    # DEBUG WINDOW
    # ═══════════════════════════════════════════════════════════
    def _open_debug_window(self):
        if hasattr(self, '_debug_win') and self._debug_win and self._debug_win.winfo_exists():
            self._debug_win.lift()
            return

        self._debug_win = tk.Toplevel(self.root)
        self._debug_win.title("🔍 Debug — Color Filter Preview")
        self._debug_win.configure(bg="#0d0d1a")
        self._debug_win.attributes('-topmost', True)
        self._debug_win.resizable(False, False)

        PANEL_D = "#1a1a2e"
        self._debug_panels = {}

        specs = [
            ("Original Frame", "frame", "#e0e0f0"),
            ("Mask TARGET (green)", "mask_target", "#00ff88"),
            ("Mask BAR (blue)", "mask_bar", "#6699ff"),
            ("COMBINED — orange = HIT", "combined", "#ff8844"),
        ]
        for idx, (title, key, col) in enumerate(specs):
            r, c = divmod(idx, 2)
            cell = tk.Frame(self._debug_win, bg=PANEL_D, padx=3, pady=3)
            cell.grid(row=r, column=c, padx=4, pady=4)
            tk.Label(cell, text=title, bg=PANEL_D, fg=col,
                     font=('Consolas', 8, 'bold')).pack()
            lbl = tk.Label(cell, bg="#080810", width=self.DEBUG_W, height=self.DEBUG_H)
            lbl.pack()
            self._debug_panels[key] = lbl

        info = tk.Frame(self._debug_win, bg="#10102a", padx=8, pady=5)
        info.grid(row=2, column=0, columnspan=2, sticky='ew', padx=4, pady=(0, 4))

        self._lbl_debug_hit = tk.Label(info, text="Hit: — px", bg="#10102a",
                                       fg="#00ff88", font=('Consolas', 10, 'bold'))
        self._lbl_debug_hit.pack(side='left')

        self._lbl_debug_fps = tk.Label(info, text="FPS: —", bg="#10102a",
                                       fg=self.CYAN, font=('Consolas', 9))
        self._lbl_debug_fps.pack(side='left', padx=12)

        self._lbl_debug_hsv = tk.Label(info, text="", bg="#10102a",
                                       fg="#8888cc", font=('Consolas', 7))
        self._lbl_debug_hsv.pack(side='left', padx=12)

        self._schedule_debug_update()

    def _schedule_debug_update(self):
        if hasattr(self, '_debug_win') and self._debug_win and self._debug_win.winfo_exists():
            self._update_debug_panels()
            self._debug_win.after(80, self._schedule_debug_update)

    def _fit_to_panel(self, img):
        h, w = img.shape[:2]
        if h == 0 or w == 0:
            return np.full((self.DEBUG_H, self.DEBUG_W, 3), (20, 20, 35), dtype=np.uint8)
        scale = min(self.DEBUG_W / w, self.DEBUG_H / h)
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_NEAREST)
        canvas = np.full((self.DEBUG_H, self.DEBUG_W, 3), (15, 15, 28), dtype=np.uint8)
        y0, x0 = (self.DEBUG_H - nh) // 2, (self.DEBUG_W - nw) // 2
        canvas[y0:y0 + nh, x0:x0 + nw] = resized
        return canvas

    def _make_colored_mask(self, mask, rgb):
        out = np.zeros((*mask.shape, 3), dtype=np.uint8)
        out[mask > 0] = rgb
        out[mask == 0] = (12, 12, 22)
        return out

    def _update_debug_panels(self):
        if not (hasattr(self, '_debug_win') and self._debug_win and self._debug_win.winfo_exists()):
            return

        with self.engine.debug_data["lock"]:
            frame = self.engine.debug_data.get("frame")
            mask1 = self.engine.debug_data.get("mask_target")
            mask2 = self.engine.debug_data.get("mask_bar")
            combined = self.engine.debug_data.get("combined")
            ov_cnt = self.engine.debug_data.get("overlap_count", 0)
            fps = self.engine.debug_data.get("fps", 0)

        thr = max(1, int(self.slider_threshold.get()))
        dot = "🟢" if ov_cnt >= thr else "🔴"
        self._lbl_debug_hit.config(
            text=f"{dot}  Hit: {ov_cnt} px  (threshold: {thr})",
            fg="#00ff88" if ov_cnt >= thr else "#ff5555")
        self._lbl_debug_fps.config(text=f"FPS: {fps:.0f}")

        parts = []
        p = self.current_profile
        if p.color1_hsv:
            parts.append(f"C1 H={p.color1_hsv[0]} S={p.color1_hsv[1]} V={p.color1_hsv[2]}")
        if p.color2_hsv:
            parts.append(f"C2 H={p.color2_hsv[0]} S={p.color2_hsv[1]} V={p.color2_hsv[2]}")
        self._lbl_debug_hsv.config(text="  |  ".join(parts))

        nd = np.full((4, 4, 3), (20, 20, 35), dtype=np.uint8)

        def show(key, img_rgb):
            if key not in self._debug_panels:
                return
            photo = ImageTk.PhotoImage(Image.fromarray(self._fit_to_panel(img_rgb)))
            self._debug_panels[key].config(image=photo)
            self._debug_panels[key].image = photo

        show("frame", cv2.cvtColor(frame, cv2.COLOR_BGR2RGB) if frame is not None else nd)
        show("mask_target", self._make_colored_mask(mask1, (0, 220, 100)) if mask1 is not None else nd)
        show("mask_bar", self._make_colored_mask(mask2, (80, 140, 255)) if mask2 is not None else nd)
        show("combined", combined if combined is not None else nd)



    # ═══════════════════════════════════════════════════════════
    # HOTKEYS
    # ═══════════════════════════════════════════════════════════
    def _register_hotkeys(self):
        def safe(fn):
            return lambda: self.root.after(0, fn)

        keyboard.add_hotkey('f5', safe(self._toggle))
        keyboard.add_hotkey('f6', safe(self._open_debug_window))
        keyboard.add_hotkey('f7', safe(self._save_profile))
        keyboard.add_hotkey('f8', safe(self._load_selected_profile))

    def _on_close(self):
        self.engine.stop()
        keyboard.unhook_all()
        logger.info("Application closed.")
        self.root.destroy()

    def run(self):
        self.root.mainloop()


# ═══════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════════╗
    ║       ⚡ SHELLS MACRO — Advanced Auto-Click      ║
    ║       Color-Based Detection for Roblox           ║
    ║                                                   ║
    ║  Hotkeys: F5=Start/Stop  F6=Debug  F7=Save       ║
    ║           F8=Load   Mouse→Top-Left = Failsafe    ║
    ╚═══════════════════════════════════════════════════╝
    """)
    app = MacroApp()
    app.run()
