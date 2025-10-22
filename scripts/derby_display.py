#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, time
from PIL import Image
from rgbmatrix import RGBMatrix, RGBMatrixOptions, graphics

# ---------------- MATRIX CONFIG ----------------
HARDWARE_MAPPING = "adafruit-hat"
ROWS, COLS, CHAIN = 32, 64, 4
PANEL_TYPE = "FM6127"
GPIO_SLOWDOWN = 4
PIXEL_MAPPER = "Rotate:180;U-mapper;Rotate:180"
DROP_PRIVS = False
DEFAULT_BRIGHTNESS = 70
FORCE_NO_HW_PULSE = False

# ---------------- Fonts ----------------
FNT_XS    = "/home/jamessteele/rpi-rgb-led-matrix/fonts/4x6.bdf"   # names + numeric values
FNT_SMALL = "/home/jamessteele/rpi-rgb-led-matrix/fonts/5x7.bdf"   # lane labels
FNT_LARGE = "/home/jamessteele/rpi-rgb-led-matrix/fonts/7x13B.bdf" # headers

def load_font(path):
    f = graphics.Font()
    f.LoadFont(path)
    return f

def load_font_with_fallback(primary, fallback):
    try:
        return load_font(primary)
    except Exception:
        return load_font(fallback)

# ---------------- Assets ----------------
PACK_LOGO = "/home/jamessteele/derby/cub-scouts-logo-png-transparent.png"

# Geometry
W, H = 128, 64
MID_X = W // 2
HALF_W = 64
HALF_PAD = 3  # relaxed to fit longest "###.### mph/fps" with 4x6

# Colors
COL_WHITE  = graphics.Color(255,255,255)
COL_DIM    = graphics.Color(180,180,180)
COL_TITLE  = graphics.Color(255,255,0)
COL_WIN    = graphics.Color(0,255,0)
COL_LINE   = graphics.Color(80,80,80)
COL_LANE_HDR = graphics.Color(180,180,255)

# ---------------- Matrix init ----------------
def make_matrix(brightness: int = DEFAULT_BRIGHTNESS) -> RGBMatrix:
    o = RGBMatrixOptions()
    o.rows, o.cols, o.chain_length = ROWS, COLS, CHAIN
    o.hardware_mapping = HARDWARE_MAPPING
    o.gpio_slowdown = GPIO_SLOWDOWN
    o.pixel_mapper_config = PIXEL_MAPPER
    o.panel_type = PANEL_TYPE
    o.drop_privileges = DROP_PRIVS
    o.brightness = max(1, min(100, brightness))
    if FORCE_NO_HW_PULSE:
        o.disable_hardware_pulsing = 1
    return RGBMatrix(options=o)

# ---------------- Helpers ----------------
def swap(matrix, off): return matrix.SwapOnVSync(off)
def draw_text(c, font, x, y, color, s): graphics.DrawText(c, font, x, y, color, s)

def text_width_by_chars(font, text: str) -> int:
    total, first = 0, True
    for ch in text or "":
        w = font.CharacterWidth(ord(ch)) or 0
        if not first: total += 1  # lib adds 1px spacing between glyphs
        total += w
        first = False
    return total

def lane_bounds(half: int):
    if half == 1: x0, x1 = 0, HALF_W
    else:         x0, x1 = HALF_W, W
    return x0 + HALF_PAD, x1 - HALF_PAD

def clamp_to_half(canvas, font, color, y, text: str, half: int):
    """Center within padded half; truncate with ellipsis only if it truly won't fit."""
    x0, x1 = lane_bounds(half)
    eff_w  = max(0, x1 - x0)
    s = (text or "")
    w = text_width_by_chars(font, s)
    if w > eff_w:
        ell = "…" if font.CharacterWidth(ord("…")) else "..."
        while s and text_width_by_chars(font, s + ell) > eff_w:
            s = s[:-1]
        if not s:
            s = ell if text_width_by_chars(font, ell) <= eff_w else ""
        else:
            s = s + ell
        w = text_width_by_chars(font, s)
    x = x0 + max(0, (eff_w - w)//2)
    graphics.DrawText(canvas, font, x, y, color, s)

def divider_bottom(canvas, height_px=27):
    y_bot, y_top = H - 1, max(0, H - 1 - height_px)
    graphics.DrawLine(canvas, MID_X, y_top, MID_X, y_bot, COL_LINE)

def divider_extended(canvas):
    """Divider that goes from 3 pixels below header to bottom."""
    y_top = 17  # 3 pixels below a 14px header
    y_bot = H - 1
    graphics.DrawLine(canvas, MID_X, y_top, MID_X, y_bot, COL_LINE)

def fmt_ss_mmm(seconds: float) -> str:
    if seconds is None or seconds < 0:
        return "00.000 s"
    total_ms = int(round(seconds * 1000.0))
    ss, mmm = (total_ms // 1000) % 60, total_ms % 1000
    return f"{ss:02d}.{mmm:03d} s"

def mph_three_decimals(mph: float) -> str:
    if mph is None or mph < 0: mph = 0.0
    return f"{mph:.3f} mph"

def fps_three_decimals(fps: float) -> str:
    if fps is None or fps < 0: fps = 0.0
    return f"{fps:.3f} fps"

def render_logo_left(canvas):
    if not os.path.exists(PACK_LOGO): return
    img = Image.open(PACK_LOGO).convert("RGB")
    img = img.resize((64 - 4, H - 4), Image.BILINEAR)
    ox, oy = 2, 2
    for y in range(img.height):
        for x in range(img.width):
            r, g, b = img.getpixel((x, y))
            canvas.SetPixel(ox + x, oy + y, r, g, b)

# ---------------- Screens ----------------
def show_idle(matrix, off, f_small, f_large, f_small_again, year_unused):
    off.Clear()
    render_logo_left(off)
    draw_text(off, f_small, 66, 12, COL_TITLE, "PINEWOOD")
    draw_text(off, f_small, 66, 21, COL_TITLE, "DERBY")
    draw_text(off, f_small_again, 66, 41, graphics.Color(200,255,200), "Press gate")
    draw_text(off, f_small_again, 66, 53, graphics.Color(200,255,200), "to arm")
    return swap(matrix, off)

def show_prerace(matrix, off, f_xs, f_large, f_small,
                 heat_no, l1_name, l1_rank, l2_name, l2_rank, year_unused):
    off.Clear()
    draw_text(off, f_small, 2, 10, COL_TITLE, "NEXT HEAT")
    draw_text(off, f_large, 40, 26, graphics.Color(200,255,200), f"Heat #{heat_no}")
    divider_bottom(off, height_px=27)

    base_y = 44
    clamp_to_half(off, f_small, COL_WHITE, base_y, "Lane 1", 1)
    clamp_to_half(off, f_xs,   COL_WHITE, base_y+12, (l1_name or ""), 1)
    clamp_to_half(off, f_small, COL_WHITE, base_y, "Lane 2", 2)
    clamp_to_half(off, f_xs,   COL_WHITE, base_y+12, (l2_name or ""), 2)

    return swap(matrix, off)

# === RESULTS (Times + Names) ===
def show_results(matrix, off, f_xs, f_large, f_xs_values,
                 heat_no: int,
                 lane1_time_s: float, lane2_time_s: float,
                 winner_lane: int,
                 l1_name: str = "", l2_name: str = "",
                 with_divider: bool = True):
    off.Clear()
    draw_text(off, f_large, 10, 14, COL_TITLE, f"HEAT {heat_no} RESULTS")
    if with_divider: divider_extended(off)

    # Names (4x6)
    clamp_to_half(off, f_xs, COL_WHITE, 26, l1_name or "", 1)
    clamp_to_half(off, f_xs, COL_WHITE, 26, l2_name or "", 2)

    # Times (now 4x6 to fit longest strings cleanly), y=50
    t1_txt, t2_txt = fmt_ss_mmm(lane1_time_s), fmt_ss_mmm(lane2_time_s)
    col1, col2 = (COL_WIN if winner_lane == 1 else COL_WHITE), (COL_WIN if winner_lane == 2 else COL_WHITE)
    clamp_to_half(off, f_xs_values, col1, 50, t1_txt, 1)
    clamp_to_half(off, f_xs_values, col2, 50, t2_txt, 2)

    return swap(matrix, off)

# === SPEED (FPS) + Names ===
def show_speed_fps(matrix, off, f_xs, f_large, f_xs_values,
                   heat_no: int, fps1: float, fps2: float,
                   winner_lane: int,
                   l1_name: str = "", l2_name: str = "",
                   with_divider: bool = True):
    off.Clear()
    draw_text(off, f_large, 46, 14, COL_TITLE, "SPEED")
    if with_divider: divider_extended(off)

    clamp_to_half(off, f_xs, COL_WHITE, 26, l1_name or "", 1)
    clamp_to_half(off, f_xs, COL_WHITE, 26, l2_name or "", 2)

    s1, s2 = fps_three_decimals(fps1), fps_three_decimals(fps2)
    col1, col2 = (COL_WIN if winner_lane == 1 else COL_WHITE), (COL_WIN if winner_lane == 2 else COL_WHITE)
    clamp_to_half(off, f_xs_values, col1, 50, s1, 1)
    clamp_to_half(off, f_xs_values, col2, 50, s2, 2)

    return swap(matrix, off)

# === EQUIVALENT SPEED (MPH) + Names ===
def show_equiv_speed(matrix, off, f_xs, f_large, f_xs_values,
                     heat_no: int, mph1: float, mph2: float,
                     winner_lane: int,
                     l1_name: str = "", l2_name: str = "",
                     with_divider: bool = True):
    off.Clear()
    draw_text(off, f_large, 10, 14, COL_TITLE, "EQUIVALENT SPEED")
    if with_divider: divider_extended(off)

    clamp_to_half(off, f_xs, COL_WHITE, 26, l1_name or "", 1)
    clamp_to_half(off, f_xs, COL_WHITE, 26, l2_name or "", 2)

    v1, v2 = mph_three_decimals(mph1), mph_three_decimals(mph2)
    col1, col2 = (COL_WIN if winner_lane == 1 else COL_WHITE), (COL_WIN if winner_lane == 2 else COL_WHITE)
    clamp_to_half(off, f_xs_values, col1, 50, v1, 1)
    clamp_to_half(off, f_xs_values, col2, 50, v2, 2)

    return swap(matrix, off)

# === COMING UP (Next 4 heats) ===
def show_coming_up(matrix, off, f_xs, f_large, upcoming_heats):
    """
    Display the next 4 (or fewer) upcoming heats.
    
    upcoming_heats: list of dicts with keys: 'heat', 'l1_name', 'l2_name'
    Example: [{'heat': 5, 'l1_name': 'Michael Y.', 'l2_name': 'Jack S.'}, ...]
    """
    off.Clear()
    draw_text(off, f_large, 20, 14, COL_TITLE, "COMING UP")
    divider_extended(off)
    
    # Display up to 4 heats in a compact format
    # Each heat gets approximately 11-12 pixels of vertical space
    start_y = 24
    spacing = 10
    
    for i, heat_info in enumerate(upcoming_heats[:4]):  # Max 4 heats
        y_pos = start_y + (i * spacing)
        heat_num = heat_info.get('heat', 0)
        l1_name = heat_info.get('l1_name', '')
        l2_name = heat_info.get('l2_name', '')
        
        # Show heat number on far left with enough space (about 12 pixels wide for "H##")
        heat_text = f"H{heat_num}"
        draw_text(off, f_xs, 1, y_pos, COL_DIM, heat_text)
        
        # Adjust lane bounds to start after the heat number
        # Lane 1: from x=14 to midpoint (64)
        # Lane 2: from midpoint (64) to end (128)
        x1_start = 14
        x1_end = HALF_W
        x2_start = HALF_W
        x2_end = W - HALF_PAD
        
        # Calculate widths and center the names
        eff_w1 = max(0, x1_end - x1_start - HALF_PAD)
        eff_w2 = max(0, x2_end - x2_start)
        
        # Lane 1 name
        w1 = text_width_by_chars(f_xs, l1_name)
        if w1 > eff_w1:
            # Truncate if needed
            ell = "…" if f_xs.CharacterWidth(ord("…")) else "..."
            s1 = l1_name
            while s1 and text_width_by_chars(f_xs, s1 + ell) > eff_w1:
                s1 = s1[:-1]
            s1 = s1 + ell if s1 else ""
            w1 = text_width_by_chars(f_xs, s1)
        else:
            s1 = l1_name
        x1 = x1_start + max(0, (eff_w1 - w1) // 2)
        draw_text(off, f_xs, x1, y_pos, COL_WHITE, s1)
        
        # Lane 2 name
        w2 = text_width_by_chars(f_xs, l2_name)
        if w2 > eff_w2:
            # Truncate if needed
            ell = "…" if f_xs.CharacterWidth(ord("…")) else "..."
            s2 = l2_name
            while s2 and text_width_by_chars(f_xs, s2 + ell) > eff_w2:
                s2 = s2[:-1]
            s2 = s2 + ell if s2 else ""
            w2 = text_width_by_chars(f_xs, s2)
        else:
            s2 = l2_name
        x2 = x2_start + max(0, (eff_w2 - w2) // 2)
        draw_text(off, f_xs, x2, y_pos, COL_WHITE, s2)
    
    return swap(matrix, off)

# === Live Timer ===
def show_race_timer(matrix, off, f_small_labels, f_large, f_xs_values,
                    heat_no: int, started_ms: float,
                    t1_locked_s: float = None, t2_locked_s: float = None,
                    with_divider: bool = True):
    off.Clear()
    draw_text(off, f_large, 36, 16, COL_TITLE, f"HEAT {heat_no}")
    if with_divider: divider_extended(off)

    now_ms = time.monotonic() * 1000.0
    elapsed_s = max(0.0, (now_ms - (started_ms or now_ms)) / 1000.0)

    # Lane labels 5x7; values 4x6 at y=50
    clamp_to_half(off, f_small_labels, COL_LANE_HDR, 28, "Lane 1", 1)
    clamp_to_half(off, f_xs_values, (COL_WIN if t1_locked_s is not None else COL_WHITE),
                  50, fmt_ss_mmm(t1_locked_s if t1_locked_s is not None else elapsed_s), 1)

    clamp_to_half(off, f_small_labels, COL_LANE_HDR, 28, "Lane 2", 2)
    clamp_to_half(off, f_xs_values, (COL_WIN if t2_locked_s is not None else COL_WHITE),
                  50, fmt_ss_mmm(t2_locked_s if t2_locked_s is not None else elapsed_s), 2)

    return swap(matrix, off)

# ---- Optional one-shot helper ----
def show_heat_result(*, heat:int, winner:int, t1_s:float, t2_s:float, mph1:float, mph2:float, year:str=None):
    m = make_matrix()
    off = m.CreateFrameCanvas()
    f_xs     = load_font_with_fallback(FNT_XS, FNT_SMALL)
    f_small  = load_font(FNT_SMALL)
    f_large  = load_font(FNT_LARGE)
    off = show_results(
        m, off, f_xs, f_large, f_xs,
        heat_no=heat, lane1_time_s=t1_s, lane2_time_s=t2_s,
        winner_lane=winner, l1_name="", l2_name="", with_divider=True
    )
    return off
