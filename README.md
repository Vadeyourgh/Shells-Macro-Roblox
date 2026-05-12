# ⚡ Shells Macro — Advanced Auto-Click for Roblox

<div align="center">

![Python](https://img.shields.io/badge/Python-3.8+-blue?logo=python&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.x-green?logo=opencv)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey?logo=windows)
![License](https://img.shields.io/badge/License-MIT-purple)

**A high-performance, color-based auto-click macro with real-time detection, anti-detection features, and a sleek dark-themed GUI.**

</div>

---

## 📋 Table of Contents

- [Features](#-features)
- [How It Works](#-how-it-works)
- [Requirements](#-requirements)
- [Installation](#-installation)
- [Quick Start](#-quick-start)
- [Configuration](#%EF%B8%8F-configuration)
- [Hotkeys](#-hotkeys)
- [Anti-Detection](#-anti-detection)
- [Debug Mode](#-debug-mode)
- [Profiles](#-profiles)
- [Troubleshooting](#-troubleshooting)
- [Disclaimer](#%EF%B8%8F-disclaimer)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🎯 **Color Detection** | HSV-based detection with per-channel tolerance for precise color matching |
| 🖱️ **Smart Clicking** | Humanized clicks with random delays and position offsets |
| 📊 **Live Statistics** | Real-time CPM, accuracy, peak overlap, and session tracking |
| 🔍 **Debug Visualization** | 4-panel live view showing masks, overlap, and combined detection |
| 💾 **Multi-Profile System** | Save/load multiple configurations for different games or scenarios |
| ⚡ **High Performance** | Configurable FPS limiter (30–500 FPS detection loop) |
| 🛡️ **Anti-Detection** | Randomized timing and click offsets to avoid bot detection |
| 📝 **Session Logging** | Automatic log files for each session with click history |
| 🎨 **Dark UI** | Modern dark-themed interface that's easy on the eyes |
| ⌨️ **Global Hotkeys** | Control the macro without switching windows |

---

## 🧠 How It Works

```
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌───────────┐
│ Screen Grab │───▶│ HSV Convert  │───▶│ Color Masks │───▶│  Overlap  │
│  (Region)   │    │  (OpenCV)    │    │ Target+Bar  │    │ Detection │
└─────────────┘    └──────────────┘    └─────────────┘    └─────┬─────┘
                                                                 │
                                                                 ▼
                   ┌──────────────┐    ┌─────────────┐    ┌───────────┐
                   │   Humanized  │◀───│  Threshold  │◀───│  Overlap  │
                   │    Click     │    │    Check    │    │   Count   │
                   └──────────────┘    └─────────────┘    └───────────┘
```

1. **Screen Capture** — Continuously grabs pixels from a user-defined screen region
2. **Color Analysis** — Converts to HSV color space and creates binary masks for two target colors
3. **Overlap Detection** — Dilates the target mask and checks for intersection with the bar mask
4. **Smart Clicking** — When overlap exceeds threshold, triggers a humanized click with optional randomization

---

## 📦 Requirements

- **Python** 3.8 or higher
- **Operating System:** Windows 10/11
- **Display:** Single or multi-monitor supported

### Python Dependencies

```
opencv-python>=4.5
numpy>=1.20
pyautogui>=0.9
Pillow>=8.0
mss>=6.0
keyboard>=0.13
```

---

## 🚀 Installation

### 1. Clone the Repository

```bash
git clone https://github.com/Vadeyourgh/Shells-Macro-Roblox.git
cd Shells-Macro-Roblox
```

### 2. Install Dependencies

```bash
pip install opencv-python numpy pyautogui Pillow mss keyboard
```

Or install all at once:

```bash
pip install -r requirements.txt
```

### 3. Run the Macro

```bash
python shells3.py
```

> **Note:** On Windows, you may need to run as Administrator for the `keyboard` module to register global hotkeys.

---

## 🎮 Quick Start

1. **Launch** the application with `python shells3.py`
2. **Select Area** — Click "Select Area" and drag a rectangle over the game's timing bar
3. **Pick Color 1 (Target)** — Click the stationary target zone color
4. **Pick Color 2 (Bar)** — Click the moving bar/indicator color
5. **Adjust Tolerance** — Fine-tune HSV tolerance sliders if detection is too loose or tight
6. **Press F5** or click Start — The macro will now auto-click when colors overlap!

---

## ⚙️ Configuration

### Color Tolerance

| Slider | Range | Description |
|--------|-------|-------------|
| **Hue ±** | 1–60 | How much hue variation to allow (color wheel) |
| **Saturation ±** | 1–120 | Saturation flexibility (vibrancy) |
| **Value ±** | 1–120 | Brightness flexibility |

### Detection Settings

| Setting | Range | Default | Description |
|---------|-------|---------|-------------|
| **Min Overlap** | 1–500 px | 5 | Minimum overlapping pixels to trigger a click |
| **Cooldown** | 50–2000 ms | 120 | Minimum time between clicks |
| **FPS Limit** | 30–500 | 120 | Detection loop speed cap |

### Advanced Settings

| Setting | Range | Default | Description |
|---------|-------|---------|-------------|
| **Humanize Clicks** | On/Off | On | Enable random delay and position offset |
| **Random Delay Min** | 0–200 ms | 10 | Minimum random delay before click |
| **Random Delay Max** | 0–500 ms | 50 | Maximum random delay before click |
| **Click Offset** | 0–20 px | 3 | Random pixel offset from cursor position |
| **Multi-Click** | 1–5 | 1 | Number of clicks per detection |

---

## ⌨️ Hotkeys

| Key | Action |
|-----|--------|
| `F5` | Start / Stop macro |
| `F6` | Open debug visualization window |
| `F7` | Save current profile |
| `F8` | Load selected profile |

**Failsafe:** Move your mouse to the **top-left corner** of the screen to emergency-stop the macro (PyAutoGUI failsafe).

---

## 🛡️ Anti-Detection

The macro includes built-in humanization to reduce the chance of bot detection:

- **Random Delay** — Each click is preceded by a small random delay (configurable min/max)
- **Position Offset** — Clicks land at slightly randomized positions around the cursor
- **Variable Timing** — Natural variation in response time between detections
- **Configurable** — All anti-detection features can be tuned or disabled

---

## 🔍 Debug Mode

Press **F6** to open the 4-panel debug window:

| Panel | Shows |
|-------|-------|
| **Original** | Raw captured frame from the scan region |
| **Target Mask** | Green areas matching Color 1 (target zone) |
| **Bar Mask** | Blue areas matching Color 2 (moving bar) |
| **Combined** | Green=Target, Blue=Bar, **Orange=Overlap (triggers click)** |

The debug window also displays:
- Real-time **FPS** of the detection loop
- Current **overlap pixel count** vs threshold
- HSV values of both picked colors

---

## 💾 Profiles

Profiles let you save and switch between different macro configurations:

- **Save** — Stores all settings (region, colors, tolerances, advanced options)
- **Load** — Restore a previously saved configuration
- **New** — Create a fresh profile with default settings
- **Delete** — Remove profiles you no longer need (Default cannot be deleted)

Profiles are stored as JSON files in the `profiles/` directory.

---

## 🔧 Troubleshooting

| Issue | Solution |
|-------|----------|
| "keyboard module not found" | Run `pip install keyboard` |
| Hotkeys not working | Run the script as Administrator |
| Colors not detecting | Open Debug (F6) and adjust tolerance sliders |
| Too many false clicks | Increase "Min Overlap" threshold |
| Clicks too slow | Decrease cooldown, increase FPS limit |
| Macro not clicking | Check that the scan area covers the timing bar |

---

## 📁 Project Structure

```
Shells-Macro-Roblox/
├── shells3.py          # Main application (all-in-one)
├── README.md           # This file
├── requirements.txt    # Python dependencies
├── profiles/           # Saved configuration profiles (auto-created)
│   └── Default.json
└── logs/               # Session logs (auto-created)
    └── session_YYYYMMDD_HHMMSS.log
```

---

## ⚠️ Disclaimer

This tool is provided for **educational purposes only**. Using macros or automation tools may violate the Terms of Service of Roblox or other games. Use at your own risk. The author is not responsible for any bans, suspensions, or other consequences resulting from the use of this software.

---

## 📄 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Made with ❤️ by [Vadeyourgh](https://github.com/Vadeyourgh)**

⭐ Star this repo if you find it useful!

</div>
