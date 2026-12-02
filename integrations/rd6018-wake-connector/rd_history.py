"""RD6018 legacy SQLite adapter. No command interfaces."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from observation_core import Sample, finite

def epoch_seconds(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.timestamp()

def utc_string(value):
    if finite(value) is None:
        raise ValueError("invalid timestamp")
    return datetime.fromtimestamp(value,timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")

def read_range(path, *, start_utc, end_utc, epoch, after_id=0, limit=5000):
    """Bounded read of timestamp range, with row-id pagination.
    Caller supplies an explicit source epoch; this does not prove continuity
    across a database replacement, restore or equipment reconnect.
    Legacy timestamp is host DB record time, not ADC time.
    """
    start,end=epoch_seconds(start_utc),epoch_seconds(end_utc)
    if start>=end or not isinstance(epoch,str) or not epoch.strip():
        raise ValueError("invalid range or epoch")
    if type(after_id) is not int or after_id<0 or type(limit) is not int or not 1<=limit<=10000:
        raise ValueError("invalid cursor or limit")
    uri=Path(path).resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True,timeout=2)) as conn:
        conn.execute("PRAGMA query_only=ON")
        # julianday normalizes existing UTC ISO time formats (Z and +00:00).
        # Keep the exact epoch bound check below, because SQLite rounds fractions.
        raw=conn.execute("""SELECT id,timestamp,voltage,current,power,temp_ext
            FROM sensor_history WHERE id>? AND
            julianday(timestamp)>=julianday(?) AND julianday(timestamp)<=julianday(?)
            ORDER BY id LIMIT ?""",(after_id,start_utc,end_utc,limit+1)).fetchall()
    result=[]
    invalid=0
    for rid,ts,u,i,p,t in raw[:limit]:
        try:
            at=epoch_seconds(ts)
        except (ValueError,TypeError,AttributeError,OverflowError):
            invalid+=1
            continue
        if not start<=at<end:
            continue
        result.append(Sample("rd6018.legacy",epoch,rid,at,finite(u),finite(i),finite(p),finite(t)))
    return result, dict(next_after_id=raw[min(len(raw),limit)-1][0] if raw else after_id,
                        has_more=len(raw)>limit,invalid_timestamps=invalid,
                        source_quality="legacy_projected",window_start=start,window_end=end)

def latest_segment(samples, *, max_gap_s, eligible):
    """Return latest contiguous eligible segment; expose subsequent samples."""
    from observation_core import same_segment
    segment=[]
    trailing=[]
    for row in reversed(samples):
        if not eligible(row):
            if segment: break
            trailing.append(row)
            continue
        if segment and not same_segment(row,segment[-1],max_gap_s):
            break
        segment.append(row)
    return list(reversed(segment)),list(reversed(trailing))
