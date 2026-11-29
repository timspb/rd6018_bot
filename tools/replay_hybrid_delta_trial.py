#!/usr/bin/env python3
"""READ-ONLY historical trial replay. No service, HA, ESP or output API."""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime.replay.hybrid_delta_trial import HybridDeltaTrial,HybridDeltaTrialRecipe

def timestamp(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()

def replay(db: Path, start: str, end: str, mode: str, recipe: HybridDeltaTrialRecipe):
    trial=HybridDeltaTrial(recipe)
    conn=sqlite3.connect(f"file:{db}?mode=ro",uri=True,timeout=10)
    try:
        rows=conn.execute(
            "SELECT timestamp,voltage,current FROM sensor_history "
            "WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
            (start,end))
        total=0; first_candidate=None; candidates=0;last=None;invalid=0
        last_reset=None
        for ts,v,i in rows:
            try:
                event=trial.observe(timestamp(ts),mode,float(v),float(i))
            except (ValueError,TypeError):
                invalid+=1
                trial.reset()
                continue
            total+=1
            last=event
            if event.status=="candidate":
                candidates+=1
                if first_candidate is None:
                    first_candidate=ts
        return {
            "mode":mode,"input":"read_only_sqlite","start":start,"end":end,
            "samples":total,"invalid_samples":invalid,
            "first_candidate":first_candidate,"candidate_samples":candidates,
            "last":asdict(last) if last else None,
            "actuation_authority":False,"profile":asdict(recipe),
        }
    finally:
        conn.close()

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",required=True,type=Path)
    ap.add_argument("--start",required=True)
    ap.add_argument("--end",required=True)
    ap.add_argument("--mode",required=True,choices=["cc","cv"],
                    help="Explicit replay assumption: SQLite does not contain CC/CV")
    ap.add_argument("--recipe-json",type=Path)
    args=ap.parse_args()
    opts=json.loads(args.recipe_json.read_text()) if args.recipe_json else {}
    print(json.dumps(replay(args.db,args.start,args.end,args.mode,
                            HybridDeltaTrialRecipe(**opts)),ensure_ascii=False))
