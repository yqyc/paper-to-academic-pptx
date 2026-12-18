#!/usr/bin/env python3
"""Time-budget guard: exit 1 (TIME_UP) once elapsed > ratio * budget.

Usage: python3 scripts/tick.py --work /app/work --budget 900 --ratio 0.8
First call records work/start_time (epoch seconds); later calls read it.
"""
import argparse
import os
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=os.environ.get("PPT_SKILL_WORK", "/app/work"))
    ap.add_argument("--budget", type=int, default=900)
    ap.add_argument("--ratio", type=float, default=0.8)
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)
    sf = os.path.join(args.work, "start_time")
    if not os.path.isfile(sf):
        with open(sf, "w") as fh:
            fh.write(str(int(time.time())))
    try:
        start = int(open(sf).read().strip())
    except Exception:
        start = int(time.time())
    elapsed = time.time() - start
    limit = args.budget * args.ratio
    if elapsed >= limit:
        print("TIME_UP elapsed=%ds limit=%ds" % (elapsed, limit))
        sys.exit(1)
    print("TIME_OK elapsed=%ds remaining=%ds" % (elapsed, limit - elapsed))
    sys.exit(0)


if __name__ == "__main__":
    main()
