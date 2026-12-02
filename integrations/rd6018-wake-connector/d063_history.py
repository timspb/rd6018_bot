"""Read existing managed D063 relaxation journal; no recorder or device I/O."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3

def read_managed_rest(path, *, session_id, run_key=None, segment=None, limit=5000):
    """Select exact session; never bind a historical run to current equipment.
    Explicit run and segment required if the session has multiple intervals.
    Existing qualification is not promoted into capacity eligibility here.
    """
    if not isinstance(session_id,str) or not session_id.strip():
        raise ValueError("session identity required")
    if (run_key is None)!=(segment is None):
        raise ValueError("run_key and segment required together")
    if run_key is not None and (not isinstance(run_key,str) or not run_key or type(segment) is not int or segment<1):
        raise ValueError("invalid run identity")
    if type(limit) is not int or not 1<=limit<=10000:
        raise ValueError("invalid limit")
    p=Path(path)
    if not p.is_file():return {"status":"UNAVAILABLE","source":"d063"}
    with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as c:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        sql="""SELECT run_key,segment,session_id,battery_id,profile,continuation,
        safe_wait_epoch_s,started_at_s,last_at_s,status,signature_json
        FROM voltage_relaxation_runs WHERE session_id=?"""
        args=[session_id]
        if run_key is not None:
            sql+=" AND run_key=? AND segment=?"
            args.extend((run_key,segment))
        found=c.execute(sql+" ORDER BY segment LIMIT 2",args).fetchall()
        if not found:return {"status":"NOT_FOUND","source":"d063"}
        if len(found)>1:return {"status":"AMBIGUOUS_RUN","source":"d063"}
        key,number,sid,bid,profile,continuation,origin,start,end,state,raw=found[0]
        samples=c.execute("""SELECT timestamp_s,elapsed_s,battery_voltage_v,
            battery_current_a,battery_temp_c,source_age_s FROM voltage_relaxation_samples
            WHERE run_key=? AND segment=? ORDER BY timestamp_s LIMIT ?""",(key,number,limit+1)).fetchall()
    try:
        signature=json.loads(raw)
    except (TypeError,ValueError):
        signature=None
    return {"status":"READ","source":"d063","run_key":key,"segment":number,
            "session_id":sid,"battery_id":bid,"profile":profile,
            "continuation":continuation,"origin_s":origin,"started_at_s":start,
            "last_at_s":end,"recorder_status":state,"signature":signature,
            "capacity_rest_qualified_by_observer":False,
            "truncated":len(samples)>limit,
            "samples":[dict(zip(("timestamp_s","elapsed_s","battery_voltage_v","battery_current_a","battery_temp_c","source_age_s"),r)) for r in samples[:limit]]}
