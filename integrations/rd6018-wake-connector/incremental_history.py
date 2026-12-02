"""Incremental, read-only observer history: bounded SQL reads and sliding trend window.
In-memory state is rebuilt after observer restart. No new durable store.
A changed or missing cursor is a discontinuity, not proven equipment continuity.
"""
from collections import deque
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import sqlite3

from observation_core import Sample, finite, same_segment, trend
from rd_history import epoch_seconds
from plateau import assess_current_plateau

class IncrementalHistory:
    def __init__(self, path, scope, *, page_size=512, max_pages=4):
        if type(page_size) is not int or not 1<=page_size<=10000 or type(max_pages) is not int or max_pages<1:
            raise ValueError("invalid read budget")
        self.path=Path(path)
        self.scope=scope
        self.page_size=page_size
        self.max_pages=max_pages
        self.start=epoch_seconds(scope.start_utc)
        self.reset()

    def reset(self):
        self.cursor=0
        self.anchor=None
        self.identity=None
        self.latest=None
        self.rows_read=0
        self.trailing=0
        self.first_after=None
        self.clear_segment()

    def clear_segment(self):
        self.window=deque()
        self.previous=None
        self.n=0
        self.q=0.
        self.wh=0.
        self.q_seconds=0.
        self.w_seconds=0.

    def ingest(self, raw):
        rid,ts,u,i,p,t=raw
        self.cursor=rid
        self.anchor=tuple(raw)
        self.rows_read+=1
        try:
            at=epoch_seconds(ts)
        except (ValueError,TypeError,AttributeError,OverflowError):
            self.latest=None
            self.clear_segment()
            return
        if at<self.start:
            # Backdated input after the observation boundary is a discontinuity.
            if self.latest is not None:
                self.latest=None
                self.clear_segment()
            return
        s=Sample("rd6018.legacy",self.scope.epoch,rid,at,finite(u),finite(i),finite(p),finite(t))
        self.latest=s
        eligible=(s.voltage_v is not None and self.scope.voltage_min<=s.voltage_v<=self.scope.voltage_max
                  and s.current_a is not None and s.current_a>=.05)
        if not eligible:
            if not self.trailing:self.first_after=s
            self.trailing+=1
            return
        if self.trailing or (self.previous is not None and not same_segment(self.previous,s,self.scope.max_gap_s)):
            self.clear_segment()
        self.trailing=0
        self.first_after=None
        a=self.previous
        if a is not None:
            dt=s.at-a.at
            self.q+=(a.current_a+s.current_a)*dt/7200
            self.q_seconds+=dt
            if a.power_w is not None and s.power_w is not None and min(a.power_w,s.power_w)>=0:
                self.wh+=(a.power_w+s.power_w)*dt/7200
                self.w_seconds+=dt
        self.n+=1
        self.previous=s
        self.window.append(s)
        while self.window and self.window[0].at<s.at-2*self.scope.window_s-self.scope.max_gap_s:
            self.window.popleft()

    def poll(self,now):
        st=self.path.stat()
        identity=(st.st_dev,st.st_ino)
        if self.identity is not None and self.identity!=identity:
            self.reset()
            return None
        self.identity=identity
        with closing(sqlite3.connect(self.path.resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            if self.anchor is not None:
                old=c.execute("SELECT id,timestamp,voltage,current,power,temp_ext FROM sensor_history WHERE id=?",(self.cursor,)).fetchone()
                if old!=self.anchor:
                    self.reset()
                    return None
            if not self.cursor:
                # Single bootstrap scan of historical rows, not a scan each poll.
                first=c.execute("SELECT id FROM sensor_history WHERE julianday(timestamp)>=julianday(?) ORDER BY id LIMIT 1",(self.scope.start_utc,)).fetchone()
                if first is None:return None
                self.cursor=first[0]-1
            more=False
            for _ in range(self.max_pages):
                raw=c.execute("SELECT id,timestamp,voltage,current,power,temp_ext FROM sensor_history WHERE id>? ORDER BY id LIMIT ?",(self.cursor,self.page_size+1)).fetchall()
                more=len(raw)>self.page_size
                for item in raw[:self.page_size]:
                    # Do not accept future rows as observations.
                    try:
                        if epoch_seconds(item[1])>=now:
                            return None
                    except (ValueError,TypeError,AttributeError,OverflowError):
                        pass
                    self.ingest(item)
                if not more:break
            if more:return None
        if self.latest is None:return None
        latest=asdict(self.latest)
        report={"epoch":self.scope.epoch,"truncated":False,"latest":latest,
                "rows_read":self.rows_read,"trailing_count":self.trailing,
                "summary":{"samples":self.n,"qin_ah":self.q if self.q_seconds else None,
                    "source_win_wh":self.wh if self.w_seconds else None,"q_coverage_s":self.q_seconds}}
        if self.previous is not None and not self.trailing:
            window=[s for s in self.window if s.at>=self.previous.at-self.scope.window_s]
            report["trends"]={"current_a":trend(window,"current_a",max_gap_s=self.scope.max_gap_s,min_span_s=self.scope.window_s*.9)}
            report["plateau"]=assess_current_plateau(self.window,window_s=self.scope.window_s,max_gap_s=self.scope.max_gap_s,slope_limit_a_h=self.scope.slope_limit,spread_limit_a=self.scope.spread_limit)
        return report
