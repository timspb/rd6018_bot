#!/usr/bin/env python3
"""Read-only import of local HA Recorder export; no HA access or physical commands."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from runtime.charge.ha_recorder_replay import compare_recorder_history


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export_json',type=Path)
    parser.add_argument('--start',required=True,help='ISO timestamp including timezone')
    parser.add_argument('--end',required=True,help='ISO timestamp including timezone')
    parser.add_argument('--step',type=int,default=30)
    parser.add_argument('--exploratory',action='store_true',help='allow stale state carry-forward for research only')
    parser.add_argument('--full-updates',action='store_true',help='parse full Recorder last_updated,last_changed,state tuples')
    args=parser.parse_args()
    raw=json.loads(args.export_json.read_text(encoding='utf-8'))
    result=compare_recorder_history(raw,start_iso=args.start,end_iso=args.end,
                                    step_s=args.step,exploratory=args.exploratory,
                                    detail='full_updates' if args.full_updates else 'state_change')
    if result['comparison'] is not None:
        # Do not flood output with every timeline event unless explicitly added later.
        comparison=result['comparison']
        result['comparison']={key:value for key,value in comparison.items() if key!='events'}
    print(json.dumps(result,sort_keys=True,ensure_ascii=False))

if __name__=='__main__':main()
