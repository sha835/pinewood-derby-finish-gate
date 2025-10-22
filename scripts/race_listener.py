#!/usr/bin/env python3
import os
import sys
import json
import time
import csv
import argparse
import serial

import derby_display as disp

# ---- Serial defaults ----
DEFAULT_PORT = "/dev/ttyACM0"
DEFAULT_BAUD = 115200

# ---- Display refresh while race is running ----
FPS = 30

# ---- Track geometry & scaling ----
TRACK_FT = 32.5      # physical length of the timed section in feet
SCALE_RATIO = 24.0   # scale factor to show "equivalent mph" (model-to-full-scale)

# ---- Event mirror (optional log) ----
EVENTS_MIRROR = "derby_data/events.jsonl"


# ------------- Utilities -------------
def log(s: str, verbose: bool):
    if verbose:
        ts = time.strftime("%H:%M:%S")
        print(f"[{ts}] {s}", flush=True)

def mirror_event(msg: dict):
    try:
        with open(EVENTS_MIRROR, "a") as f:
            f.write(json.dumps(msg) + "\n")
    except Exception:
        pass

def decode_line(line: str):
    line = (line or "").strip()
    if not line:
        return None
    try:
        return json.loads(line)
    except Exception:
        return None

def load_heats(path="derby_data/heats.csv"):
    """
    heats.csv expected columns: heat, lane1_name, lane1_rank, lane2_name, lane2_rank
    """
    table = {}
    if not os.path.exists(path):
        return table
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            try:
                h = int((row.get("heat") or "").strip())
            except Exception:
                continue
            table[h] = {
                "l1_name": (row.get("lane1_name") or "Lane 1"),
                "l1_rank": (row.get("lane1_rank") or ""),
                "l2_name": (row.get("lane2_name") or "Lane 2"),
                "l2_rank": (row.get("lane2_rank") or ""),
            }
    return table

def load_full_schedule(path="derby_data/heats_full.csv"):
    """
    Load the complete schedule from heats_full.csv
    Returns: list of dicts with keys: session, heat, bracket, round, match_id, lane1_name, lane2_name
    """
    schedule = []
    if not os.path.exists(path):
        return schedule
    
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            try:
                schedule.append({
                    'session': int(row.get('session', 0)),
                    'heat': int(row.get('heat', 0)),
                    'bracket': row.get('bracket', ''),
                    'round': int(row.get('round', 0)),
                    'match_id': row.get('match_id', ''),
                    'lane1_name': row.get('lane1_name', 'TBD'),
                    'lane2_name': row.get('lane2_name', 'TBD'),
                })
            except Exception:
                continue
    
    return schedule

def get_upcoming_heats(schedule, current_heat, max_heats=4):
    """
    Get the next heats in the same session as current_heat.
    Returns list of up to max_heats upcoming heats.
    """
    if not schedule or current_heat is None:
        return []
    
    # Find current heat in schedule
    current_session = None
    for i, heat_info in enumerate(schedule):
        if heat_info['heat'] == current_heat:
            current_session = heat_info['session']
            # Get remaining heats in this session
            upcoming = []
            for j in range(i + 1, len(schedule)):
                next_heat = schedule[j]
                if next_heat['session'] == current_session:
                    upcoming.append({
                        'heat': next_heat['heat'],
                        'l1_name': format_display_name(next_heat['lane1_name']),
                        'l2_name': format_display_name(next_heat['lane2_name'])
                    })
                    if len(upcoming) >= max_heats:
                        break
                else:
                    # Session changed, stop looking
                    break
            return upcoming
    
    return []

def wait_for_heat_row(target_heat: int, timeout=6.0, poll=0.05, path="derby_data/heats.csv"):
    """
    Poll heats.csv for up to `timeout` seconds until the row for `target_heat` exists.
    Returns the whole lookup table (so the caller can grab target_heat from it).
    """
    t0 = time.monotonic()
    while True:
        table = load_heats(path)
        if target_heat in table:
            return table
        if time.monotonic() - t0 >= timeout:
            return table
        time.sleep(poll)

def format_display_name(full: str) -> str:
    """
    Format racer name as 'First LastInitial.' with first name capped at 8 chars.
      - 'Christopher Smith' -> 'Christop S.'
      - 'Mary Ann Johnson' -> 'Mary Ann J.'
      - 'Henry' -> 'Henry'
    """
    parts = [p for p in (full or "").strip().split() if p]
    if not parts:
        return ""
    first = parts[0][:8]
    last_initial = (parts[-1][0] + ".") if len(parts) >= 2 else ""
    return f"{first} {last_initial}".strip()

def fps_from_seconds(seconds: float) -> float:
    if not seconds or seconds <= 0.0:
        return 0.0
    return TRACK_FT / seconds

def mph_from_seconds(seconds: float) -> float:
    if not seconds or seconds <= 0.0:
        return 0.0
    ft_per_s = TRACK_FT / seconds
    mph = ft_per_s * 3600.0 / 5280.0
    return mph * SCALE_RATIO


# ------------- Main loop -------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=DEFAULT_PORT)
    ap.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--pause", type=float, default=8.0,
                    help="Seconds to show each post-race screen (results, speed, equivalent speed)")
    args = ap.parse_args()

    verbose = args.verbose
    pause_s = max(0.5, args.pause)

    # ---- Initialize LED matrix and fonts (match derby_display signatures) ----
    matrix = disp.make_matrix()
    off    = matrix.CreateFrameCanvas()

    # Fonts: 4x6 (names & values), 5x7 (lane labels), 7x13B (headers)
    f_xs     = disp.load_font_with_fallback(disp.FNT_XS, disp.FNT_SMALL)  # 4x6 with fallback to 5x7
    f_small  = disp.load_font(disp.FNT_SMALL)                              # 5x7
    f_large  = disp.load_font(disp.FNT_LARGE)                              # 7x13B

    # Idle splash
    off = disp.show_idle(matrix, off, f_small, f_large, f_small, "")
    log("Display initialized; idle shown.", verbose)

    # Load full schedule once at startup
    full_schedule = load_full_schedule("derby_data/heats_full.csv")
    log(f"Loaded {len(full_schedule)} heats from schedule.", verbose)

    # ---- Open serial port ----
    try:
        ser = serial.Serial(args.port, args.baud, timeout=0.01)
    except Exception as e:
        print(f"ERROR: Cannot open serial {args.port} @ {args.baud}: {e}", file=sys.stderr)
        sys.exit(1)

    # ---- State ----
    current_heat = None
    current_l1_name = "Lane 1"
    current_l2_name = "Lane 2"

    lane1_time_s = None
    lane2_time_s = None

    race_active = False
    start_ms = None
    last_draw = 0.0

    # ---- Loop ----
    while True:
        raw = ser.readline().decode(errors="ignore")
        msg = decode_line(raw)

        # Keep refreshing the live timer while race is active, even if no new serial data
        now = time.time()
        if race_active and start_ms is not None and (now - last_draw) >= (1.0 / FPS):
            last_draw = now
            off = disp.show_race_timer(
                matrix, off, f_small, f_large, f_xs,
                current_heat, start_ms,
                t1_locked_s=lane1_time_s, t2_locked_s=lane2_time_s,
                with_divider=True
            )

        if msg is None:
            time.sleep(0.003)
            continue

        mirror_event(msg)
        log(f"SERIAL: {msg}", verbose)

        # ====== STATES FROM ARDUINO ======
        # 1) ARMED: New heat is about to start; display prerace with names
        if msg.get("status") == "armed":
            try:
                current_heat = int(msg.get("heat"))
            except Exception:
                current_heat = None

            lane1_time_s = None
            lane2_time_s = None
            race_active = False
            start_ms = None

            # Pull racer names for current heat, then apply display formatting
            heats = wait_for_heat_row(current_heat, timeout=6.0, poll=0.05, path="derby_data/heats.csv")
            info = heats.get(current_heat, {})

            current_l1_name = format_display_name(info.get("l1_name", "Lane 1"))
            current_l2_name = format_display_name(info.get("l2_name", "Lane 2"))

            log(f"ARMED heat {current_heat}: L1='{current_l1_name}' vs L2='{current_l2_name}'", verbose)
            off = disp.show_prerace(
                matrix, off, f_xs, f_large, f_small,
                current_heat, current_l1_name, "", current_l2_name, "", ""
            )
            continue

        # 2) START: Gate opened; begin live timer
        if msg.get("event") == "start":
            race_active = True
            start_ms = time.monotonic() * 1000.0
            last_draw = 0.0
            log(f"START heat {current_heat} at {start_ms:.0f} ms (monotonic).", verbose)
            off = disp.show_race_timer(
                matrix, off, f_small, f_large, f_xs,
                current_heat, start_ms,
                t1_locked_s=lane1_time_s, t2_locked_s=lane2_time_s,
                with_divider=True
            )
            continue

        # 3) FINISH: A lane tripped; lock that lane's time on the live timer
        if msg.get("event") == "finish":
            try:
                lane = int(msg.get("lane", 0))
            except Exception:
                lane = 0
            t_us = int(msg.get("t_us", 0))
            t_s = t_us / 1_000_000.0 if t_us else 0.0

            if lane == 1:
                lane1_time_s = t_s
            elif lane == 2:
                lane2_time_s = t_s

            log(f"FINISH lane {lane}: {t_s:.6f} s", verbose)
            off = disp.show_race_timer(
                matrix, off, f_small, f_large, f_xs,
                current_heat, start_ms or (time.monotonic() * 1000.0),
                t1_locked_s=lane1_time_s, t2_locked_s=lane2_time_s,
                with_divider=True
            )
            continue

        # 4) RESULT SUMMARY: Full heat summary from Arduino (winner + raw times)
        if "heat" in msg and ("winner" in msg or "lane1_us" in msg or "lane2_us" in msg):
            try:
                hno = int(msg.get("heat", current_heat or 0))
            except Exception:
                hno = current_heat or 0

            lane1_us = int(msg.get("lane1_us", 0))
            lane2_us = int(msg.get("lane2_us", 0))

            t1 = (lane1_us / 1_000_000.0) if lane1_us else (lane1_time_s or 0.0)
            t2 = (lane2_us / 1_000_000.0) if lane2_us else (lane2_time_s or 0.0)

            # Winner fallback if not provided
            try:
                winner = int(msg.get("winner", 0))
            except Exception:
                winner = 0
            if winner not in (1, 2):
                # Infer winner by lower time when both present; default to lane 1 otherwise
                if (t1 or 0) > 0 and (t2 or 0) > 0:
                    winner = 1 if t1 < t2 else 2
                else:
                    winner = 1 if (t1 or 0) > 0 else 2

            fps1 = fps_from_seconds(t1)
            fps2 = fps_from_seconds(t2)
            mph1 = mph_from_seconds(t1)
            mph2 = mph_from_seconds(t2)

            race_active = False
            start_ms = None

            log(
                f"RESULT heat {hno}: winner lane {winner}, "
                f"L1={t1:.6f}s ({fps1:.3f} fps / {mph1:.3f} mph), "
                f"L2={t2:.6f}s ({fps2:.3f} fps / {mph2:.3f} mph)",
                verbose
            )

            # ---- Post-race sequence ----
            # (1) Results with times + names
            off = disp.show_results(
                matrix, off, f_xs, f_large, f_xs,
                heat_no=hno,
                lane1_time_s=t1, lane2_time_s=t2,
                winner_lane=winner,
                l1_name=current_l1_name, l2_name=current_l2_name,
                with_divider=True
            )
            time.sleep(pause_s)

            # (2) Speed (fps) + names
            off = disp.show_speed_fps(
                matrix, off, f_xs, f_large, f_xs,
                heat_no=hno, fps1=fps1, fps2=fps2,
                winner_lane=winner,
                l1_name=current_l1_name, l2_name=current_l2_name,
                with_divider=True
            )
            time.sleep(pause_s)

            # (3) Equivalent Speed (mph) + names
            off = disp.show_equiv_speed(
                matrix, off, f_xs, f_large, f_xs,
                heat_no=hno, mph1=mph1, mph2=mph2,
                winner_lane=winner,
                l1_name=current_l1_name, l2_name=current_l2_name,
                with_divider=True
            )
            time.sleep(pause_s)

            # (4) Coming Up - show next heats in current session
            upcoming = get_upcoming_heats(full_schedule, hno, max_heats=4)
            if upcoming:
                log(f"Showing {len(upcoming)} upcoming heats in current session", verbose)
                off = disp.show_coming_up(matrix, off, f_xs, f_large, upcoming)
                time.sleep(pause_s)
            else:
                log("No more heats in current session", verbose)

            # Ready for next ARM
            continue


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
