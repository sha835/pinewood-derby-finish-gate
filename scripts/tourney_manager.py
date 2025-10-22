#!/usr/bin/env python3
"""
Session-based tournament manager
- Loads racers (name,rank)
- Builds full double-elimination bracket
- Pre-generates a complete, ordered heat list with sessions:
    Session 1: WB Round 1
    Session 2: LB Round 1
    Session 3: WB Round 2
    Session 4: LB Round 2
    ... (alternating until GF)
- Writes a master schedule: heats_full.csv (all heats, with session, bracket, match_id)
- Maintains tourney_state.json as results arrive (from events.jsonl mirrored by race_listener.py)
- On each ARMED event, writes heats.csv (single row for that heat) and now_racing.json so
  the display and bracket viewer can show "Now Racing".
- Lane alternation: respected per racer when assigning a heat (tracked in state).
"""
import json, csv, os, sys, time, argparse, random, math
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Tuple

OUTDIR_DEFAULT = "."
EVENTS_FILE_DEFAULT = "events.jsonl"    # written by race_listener.py
HEATS_FILE_DEFAULT = "heats.csv"        # consumed by race_listener.py (single current heat row)
STATE_FILE_DEFAULT = "tourney_state.json"
ASSIGN_LOG_DEFAULT = "assignments.jsonl"
HEATS_FULL_DEFAULT = "heats_full.csv"   # full schedule
NOW_RACING_DEFAULT = "now_racing.json"  # for bracket viewer overlay

@dataclass
class Racer:
    id: int
    name: str
    rank: str = ""
    last_lane: Optional[int] = None  # 1 or 2

@dataclass
class Match:
    id: str                         # e.g., "WB-R1-M1", "LB-R3-M2", "GF-1"
    bracket: str                    # "WB" or "LB" or "GF"
    round_no: int                   # 1-based; GF uses 1 then 2 (if reset)
    slot_a: Optional[int] = None    # racer id for side A
    slot_b: Optional[int] = None    # racer id for side B
    source_a: Optional[str] = None  # e.g., "W:WB-R1-M1" or "L:WB-R2-M3"
    source_b: Optional[str] = None
    winner_id: Optional[int] = None
    loser_id: Optional[int] = None
    heat_no: Optional[int] = None   # assigned heat number (session order index)
    complete: bool = False
    lane1_id: Optional[int] = None
    lane2_id: Optional[int] = None
    session: Optional[int] = None   # session this match belongs to

@dataclass
class TourneyState:
    racers: Dict[int, Racer] = field(default_factory=dict)
    matches: Dict[str, Match] = field(default_factory=dict)
    ready_queue: List[str] = field(default_factory=list)  # not used for session order but kept
    events_offset: int = 0

def next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p

def load_racers_from_csv(path: str) -> List[Tuple[str, str]]:
    out = []
    with open(path, newline="") as f:
        r = csv.DictReader(f)
        for row in r:
            out.append((row.get("name","").strip(), row.get("rank","").strip()))
    return out

def init_state(racer_rows: List[Tuple[str,str]]) -> TourneyState:
    random.shuffle(racer_rows)
    racers = {}
    for i,(nm, rk) in enumerate(racer_rows, start=1):
        racers[i] = Racer(id=i, name=nm, rank=rk)
    st = TourneyState(racers=racers)
    build_bracket(st)
    seed_initial_matches(st)
    assign_sessions_and_heat_numbers(st)
    return st

def build_bracket(st: TourneyState):
    N = len(st.racers)
    M = next_pow2(N)
    wb_rounds = int(math.log2(M))

    # Winners bracket
    for r in range(1, wb_rounds+1):
        num_matches = M // (2**r)
        for m in range(1, num_matches+1):
            mid = f"WB-R{r}-M{m}"
            st.matches[mid] = Match(id=mid, bracket="WB", round_no=r)

    # Wire WB (sources)
    for m in range(1, M//2 + 1):
        st.matches[f"WB-R1-M{m}"].source_a = None
        st.matches[f"WB-R1-M{m}"].source_b = None
    for r in range(2, wb_rounds+1):
        num_matches = M // (2**r)
        for m in range(1, num_matches+1):
            A = f"WB-R{r-1}-M{2*m-1}"
            B = f"WB-R{r-1}-M{2*m}"
            cur = f"WB-R{r}-M{m}"
            st.matches[cur].source_a = f"W:{A}"
            st.matches[cur].source_b = f"W:{B}"

    # Losers bracket (classic 2*wb_rounds - 1 rounds)
    lb_rounds = 2*wb_rounds - 1
    for r in range(1, lb_rounds+1):
        # count shrinks every two rounds
        if r == 1:
            num_matches = max(1, (M//2)//2) if wb_rounds >= 2 else max(1, N//2)
        else:
            step = (r-1)//2 + 1
            num_matches = max(1, M // (2**(step+1)))
        for m in range(1, num_matches+1):
            mid = f"LB-R{r}-M{m}"
            st.matches[mid] = Match(id=mid, bracket="LB", round_no=r)

    # WB losers slots
    wb_loser_slots: Dict[int, List[str]] = {}
    for r in range(1, wb_rounds+1):
        num_matches = M // (2**r)
        wb_loser_slots[r] = [f"L:WB-R{r}-M{k}" for k in range(1, num_matches+1)]

    # Wire LB sources (simple, consistent mapping)
    prev_lb_round_ids: List[str] = []
    for r in range(1, lb_rounds+1):
        cur_round = [mid for mid,m in st.matches.items() if m.bracket=="LB" and m.round_no==r]
        cur_round.sort(key=lambda x: int(x.split("M")[1]))
        if r == 1:
            losers = wb_loser_slots.get(1, [])
            for i, mid in enumerate(cur_round):
                st.matches[mid].source_a = losers[2*i]   if 2*i   < len(losers) else None
                st.matches[mid].source_b = losers[2*i+1] if 2*i+1 < len(losers) else None
        else:
            prev = prev_lb_round_ids
            losers_round = 1 + (r//2)
            losers = wb_loser_slots.get(losers_round, [])
            for i, mid in enumerate(cur_round):
                srcW = f"W:{prev[i]}" if i < len(prev) else None
                srcL = losers[i] if i < len(losers) else None
                if r % 2 == 1:
                    st.matches[mid].source_a = srcW
                    st.matches[mid].source_b = srcL
                else:
                    st.matches[mid].source_a = srcL
                    st.matches[mid].source_b = srcW
        prev_lb_round_ids = cur_round

    # Grand Final
    wb_final = f"WB-R{wb_rounds}-M1"
    lb_final = f"LB-R{lb_rounds}-M1"
    st.matches["GF-1"] = Match(id="GF-1", bracket="GF", round_no=1, source_a=f"W:{wb_final}", source_b=f"W:{lb_final}")
    st.matches["GF-2"] = Match(id="GF-2", bracket="GF", round_no=2, source_a="W:GF-1", source_b="L:GF-1")

def seed_initial_matches(st: TourneyState):
    N = len(st.racers)
    M = next_pow2(N)
    seeds = list(st.racers.keys())
    while len(seeds) < M:
        seeds.append(None)
    idx = 0
    for m in range(1, M//2 + 1):
        mid = f"WB-R1-M{m}"
        a = seeds[idx]; b = seeds[idx+1]; idx += 2
        st.matches[mid].slot_a = a
        st.matches[mid].slot_b = b
        # auto-advance BYEs
        if a is None and b is not None:
            st.matches[mid].winner_id = b
            st.matches[mid].complete = True
        elif b is None and a is not None:
            st.matches[mid].winner_id = a
            st.matches[mid].complete = True
        elif a is None and b is None:
            st.matches[mid].complete = True

def resolve_source(st: TourneyState, src: Optional[str]) -> Optional[int]:
    if not src: return None
    side, mid = src.split(":", 1)
    m = st.matches.get(mid)
    if not m: return None
    if side == "W": return m.winner_id
    return m.loser_id

def compute_slots(st: TourneyState, m: Match):
    if m.slot_a is None:
        m.slot_a = resolve_source(st, m.source_a)
    if m.slot_b is None:
        m.slot_b = resolve_source(st, m.source_b)

def assign_sessions_and_heat_numbers(st: TourneyState):
    """Produce an ordered list of matches grouped by sessions: WB and LB alternate by round."""
    # Gather rounds
    wb_rounds = sorted({m.round_no for m in st.matches.values() if m.bracket=="WB"})
    lb_rounds = sorted({m.round_no for m in st.matches.values() if m.bracket=="LB"})
    sessions: List[List[str]] = []
    # Start with WB R1 as session 1, then LB R1 as session 2, etc., until exhausted
    max_pairs = max(len(wb_rounds), len(lb_rounds))
    for i in range(max_pairs):
        if i < len(wb_rounds):
            r = wb_rounds[i]
            wb_ids = [mid for mid,m in st.matches.items() if m.bracket=="WB" and m.round_no==r]
            wb_ids.sort(key=lambda x: int(x.split("M")[1]))
            sessions.append(wb_ids)
        if i < len(lb_rounds):
            r = lb_rounds[i]
            lb_ids = [mid for mid,m in st.matches.items() if m.bracket=="LB" and m.round_no==r]
            lb_ids.sort(key=lambda x: int(x.split("M")[1]))
            sessions.append(lb_ids)
    # Append GF as last session
    gf_ids = [mid for mid,m in st.matches.items() if m.bracket=="GF"]
    gf_ids.sort(key=lambda x: st.matches[x].round_no)
    if gf_ids:
        sessions.append(gf_ids)

    # Assign session numbers and sequential heat numbers
    heat_counter = 1
    for s_idx, mids in enumerate(sessions, start=1):
        for mid in mids:
            st.matches[mid].session = s_idx
            st.matches[mid].heat_no = heat_counter
            heat_counter += 1

def save_master_schedule(st: TourneyState, path: str):
    """Write heats_full.csv: session, heat, bracket, round, match_id, lane1_name, lane2_name (current best-known)."""
    fieldnames = ["session","heat","bracket","round","match_id","lane1_name","lane1_rank","lane2_name","lane2_rank"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        # ordered by heat_no
        items = sorted(st.matches.values(), key=lambda m: (m.heat_no or 10**9))
        for m in items:
            compute_slots(st, m)
            a = st.racers.get(m.slot_a) if m.slot_a else None
            b = st.racers.get(m.slot_b) if m.slot_b else None
            w.writerow({
                "session": m.session or 0,
                "heat": m.heat_no or 0,
                "bracket": m.bracket,
                "round": m.round_no,
                "match_id": m.id,
                "lane1_name": a.name if a else "TBD",
                "lane1_rank": a.rank if a else "",
                "lane2_name": b.name if b else "TBD",
                "lane2_rank": b.rank if b else "",
            })

def save_state(st: TourneyState, path: str):
    payload = {
        "racers": {rid: asdict(rc) for rid,rc in st.racers.items()},
        "matches": {mid: asdict(m) for mid,m in st.matches.items()},
        "events_offset": st.events_offset,
    }
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)

def load_state(path: str) -> TourneyState:
    with open(path) as f:
        d = json.load(f)
    st = TourneyState()
    st.racers = {int(k): Racer(**v) for k,v in d["racers"].items()}
    st.matches = {k: Match(**v) for k,v in d["matches"].items()}
    st.events_offset = int(d.get("events_offset", 0))
    return st

def short_name(full: str) -> str:
    # "Henry S." style
    parts = [p for p in full.split() if p]
    if not parts: return full
    if len(parts) == 1: return parts[0]
    return f"{parts[0]} {parts[-1][0]}."

def write_heats_csv(path: str, heat_no: int, lane1_name: str, lane1_rank: str, lane2_name: str, lane2_rank: str):
    fieldnames = ["heat","lane1_name","lane1_rank","lane2_name","lane2_rank"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerow({
            "heat": heat_no,
            "lane1_name": short_name(lane1_name),
            "lane1_rank": lane1_rank,
            "lane2_name": short_name(lane2_name),
            "lane2_rank": lane2_rank
        })

def append_assignment(assign_log: str, heat_no: int, match_id: str, lane1_id: int, lane2_id: int):
    rec = {"type": "assignment", "heat": heat_no, "match": match_id, "lane1_id": lane1_id, "lane2_id": lane2_id, "ts": time.time()}
    with open(assign_log, "a") as f:
        f.write(json.dumps(rec) + "\n")

def write_now_racing(path: str, heat_no: int, match_id: str, lane1: str, lane2: str, session: int, bracket: str, round_no: int):
    obj = {
        "heat": heat_no,
        "match_id": match_id,
        "lane1_name": short_name(lane1),
        "lane2_name": short_name(lane2),
        "session": session,
        "bracket": bracket,
        "round": round_no,
        "ts": time.time()
    }
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)

def assign_lanes(st: TourneyState, a_id: int, b_id: int) -> Tuple[int,int]:
    a = st.racers[a_id]; b = st.racers[b_id]
    s1 = (1 if a.last_lane==1 else 0) + (1 if b.last_lane==2 else 0)
    s2 = (1 if b.last_lane==1 else 0) + (1 if a.last_lane==2 else 0)
    if s2 < s1: return (b_id, a_id)
    return (a_id, b_id)

def handle_armed_event(st: TourneyState, heat_no: int, heats_file: str, assign_log: str, now_racing_path: str):
    # Find the match with this heat number from the precomputed schedule
    target = None
    for m in st.matches.values():
        if m.heat_no == heat_no:
            target = m; break
    if not target:
        # write placeholder to keep LED from showing defaults
        write_heats_csv(heats_file, heat_no, "TBD", "", "TBD", "")
        return

    # Fill slots from sources (in case not computed yet)
    compute_slots(st, target)
    if target.slot_a is None or target.slot_b is None:
        # unknown inputs yet -> placeholder names
        write_heats_csv(heats_file, heat_no, "TBD", "", "TBD", "")
        return

    a_id = target.slot_a; b_id = target.slot_b
    lane1_id, lane2_id = assign_lanes(st, a_id, b_id)
    lane1 = st.racers[lane1_id]; lane2 = st.racers[lane2_id]

    # Update last lanes
    st.racers[lane1_id].last_lane = 1
    st.racers[lane2_id].last_lane = 2

    # Persist lane assignment to the match (not strictly necessary)
    target.lane1_id = lane1_id
    target.lane2_id = lane2_id

    # Write single-row heats.csv for this heat
    write_heats_csv(heats_file, heat_no, lane1.name, lane1.rank, lane2.name, lane2.rank)
    append_assignment(assign_log, heat_no, target.id, lane1_id, lane2_id)
    write_now_racing(now_racing_path, heat_no, target.id, lane1.name, lane2.name, target.session or 0, target.bracket, target.round_no)

def load_assignments(assign_log: str) -> Dict[int, Dict[str,int]]:
    out: Dict[int, Dict[str,int]] = {}
    if not os.path.exists(assign_log): return out
    with open(assign_log) as f:
        for line in f:
            try:
                rec = json.loads(line.strip())
            except Exception:
                continue
            if rec.get("type") == "assignment":
                out[int(rec["heat"])] = rec
    return out

def push_result(st: TourneyState, mid: str, winner_id: int, loser_id: int):
    m = st.matches[mid]
    if m.complete: return
    m.winner_id = winner_id
    m.loser_id = loser_id
    m.complete = True

def process_result_event(st: TourneyState, heat_no: int, winner_lane: int, dnf_list: List[int], assign_log: str):
    assign = load_assignments(assign_log).get(heat_no)
    if not assign:
        return
    mid = assign["match"]
    lane1_id = assign["lane1_id"]
    lane2_id = assign["lane2_id"]
    if winner_lane == 1:
        winner_id, loser_id = lane1_id, lane2_id
    elif winner_lane == 2:
        winner_id, loser_id = lane2_id, lane1_id
    else:
        if 1 in dnf_list and 2 not in dnf_list:
            winner_id, loser_id = lane2_id, lane1_id
        elif 2 in dnf_list and 1 not in dnf_list:
            winner_id, loser_id = lane1_id, lane2_id
        else:
            return
    push_result(st, mid, winner_id, loser_id)

def tail_events(st: TourneyState, events_path: str):
    if not os.path.exists(events_path):
        return []
    evs = []
    with open(events_path, "r") as f:
        f.seek(st.events_offset)
        for line in f:
            try:
                msg = json.loads(line.strip())
            except Exception:
                continue
            evs.append(msg)
        st.events_offset = f.tell()
    return evs

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--racers", help="CSV with columns: name,rank")
    ap.add_argument("--interactive", action="store_true", help="Prompt to enter racers")
    ap.add_argument("--state", default=STATE_FILE_DEFAULT)
    ap.add_argument("--events", default=EVENTS_FILE_DEFAULT)
    ap.add_argument("--heats", default=HEATS_FILE_DEFAULT)
    ap.add_argument("--assignlog", default=ASSIGN_LOG_DEFAULT)
    ap.add_argument("--heatsfull", default=HEATS_FULL_DEFAULT)
    ap.add_argument("--nowracing", default=NOW_RACING_DEFAULT)
    ap.add_argument("--outdir", default=OUTDIR_DEFAULT)
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    state_path = os.path.join(args.outdir, args.state)
    events_path = os.path.join(args.outdir, args.events)
    heats_path = os.path.join(args.outdir, args.heats)
    assign_path = os.path.join(args.outdir, args.assignlog)
    heatsfull_path = os.path.join(args.outdir, args.heatsfull)
    nowracing_path = os.path.join(args.outdir, args.nowracing)

    if os.path.exists(state_path):
        st = load_state(state_path)
    else:
        if args.racers:
            rows = load_racers_from_csv(args.racers)
        elif args.interactive:
            rows = interactive_racers()
        else:
            print("Provide --racers CSV or use --interactive to enter racers.", file=sys.stderr)
            sys.exit(2)
        if len(rows) < 2:
            print("Need at least 2 racers.", file=sys.stderr)
            sys.exit(2)
        st = init_state(rows)
        save_state(st, state_path)

    # Always refresh master schedule on boot so you can print it
    save_master_schedule(st, heatsfull_path)

    print("Session-based Tourney Manager running.")
    print(f"- State:        {state_path}")
    print(f"- Schedule:     {heatsfull_path}")
    print(f"- Events:       {events_path}")
    print(f"- Heats (live): {heats_path}")
    print(f"- Assignments:  {assign_path}")
    print(f"- Now Racing:   {nowracing_path}")

    while True:
        for ev in tail_events(st, events_path):
            if ev.get("status") == "armed" and "heat" in ev:
                heat_no = int(ev["heat"])
                handle_armed_event(st, heat_no, heats_path, assign_path, nowracing_path)
                save_state(st, state_path)
                save_master_schedule(st, heatsfull_path)  # updates names as they become known
            if (ev.get("result") == "complete" or "winner" in ev) and "heat" in ev:
                heat_no = int(ev["heat"])
                winner_lane = int(ev.get("winner", 0))
                dnf_list = ev.get("dnf", [])
                process_result_event(st, heat_no, winner_lane, dnf_list, assign_path)
                save_state(st, state_path)
                save_master_schedule(st, heatsfull_path)
        time.sleep(0.05)

if __name__ == "__main__":
    main()
