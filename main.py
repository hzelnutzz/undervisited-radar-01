#!/usr/bin/env python3
"""make.fun radar: rank eligible games most likely to break 100k visits in 30 days.

Reads one JSON object per ``<id>.in`` file from MAKEFUN_INPUT_DIR (default
/input) and writes ``{"ranked": [...]}`` to MAKEFUN_OUTPUT_DIR/<id>.out.
Standard library only, deterministic.
"""

import json
import math
import os
import sys
from statistics import median

DEFAULT_INPUT_DIR = "/input"
DEFAULT_OUTPUT_DIR = "/output"

ELIGIBLE_MAX_VISITS = 25000
DRIFT_MIN = 0.9
TOP_N = 10


def safe_ratio(numerator, denominator):
    return numerator / (denominator + 1)


def platform_drift(games):
    """Median 7-day window ratio across already-large games."""
    ratios = []
    for game in games:
        visits = game.get("visits", 0) or 0
        if visits < ELIGIBLE_MAX_VISITS:
            continue
        daily = game.get("daily_visits") or []
        if len(daily) < 14:
            continue
        recent = sum(daily[-7:]) + 1
        early = sum(daily[:7]) + 1
        ratios.append(recent / early)
    if not ratios:
        return None
    return median(ratios)


def window_slope(daily):
    """Last nonzero of daily[-5:] divided by its first nonzero."""
    window = daily[-5:]
    values = [value for value in window if value != 0]
    if not values:
        return 0.0
    return values[-1] / values[0]


def score_game(game):
    daily = game.get("daily_visits") or []
    visits = game.get("visits", 0) or 0
    favorites = game.get("favorites", 0) or 0
    avg_session = game.get("avg_session_min", 0) or 0

    recent_total = sum(daily[-7:])
    f1 = math.log(recent_total + 1)

    m3 = sum(daily[-3:]) / 3
    m4 = sum(daily[-7:-3]) / 4
    f2 = math.log(max(m3 / (m4 + 1), 0.1))

    f3 = favorites / (visits + 1)
    f4 = avg_session
    f5 = math.log(max(window_slope(daily), 0.1))

    return 0.48 * f1 + 0.96 * f2 + 8.0 * f3 + 0.058 * f4 + 0.18 * f5


def rank(snapshot):
    games = snapshot.get("games") or []

    drift = platform_drift(games)
    if drift is None or drift < DRIFT_MIN:
        return []

    scored = []
    for game in games:
        visits = game.get("visits", 0) or 0
        if visits >= ELIGIBLE_MAX_VISITS:
            continue
        game_id = game.get("id")
        if game_id is None:
            continue
        scored.append((score_game(game), game_id))

    scored.sort(key=lambda pair: (-pair[0], str(pair[1])))
    return [game_id for _, game_id in scored[:TOP_N]]


def process_file(in_path, out_path):
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    ranked = rank(snapshot)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": ranked}, separators=(",", ":")))
        handle.write("\n")


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR") or DEFAULT_INPUT_DIR
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or DEFAULT_OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)

    if not os.path.isdir(input_dir):
        print(f"input directory not found: {input_dir}", file=sys.stderr)
        return 1

    for name in sorted(os.listdir(input_dir)):
        if not name.endswith(".in"):
            continue
        stem = name[: -len(".in")]
        in_path = os.path.join(input_dir, name)
        out_path = os.path.join(output_dir, stem + ".out")
        try:
            process_file(in_path, out_path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            print(f"skipping {name}: {exc}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
