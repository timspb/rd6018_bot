"""Experimental sustained-delta detector for external Pb Mix.

Never grants actuation authority. Consume fresh samples in timestamp order.
Separate CC Vmax -> voltage fall from CV Imin -> current rise. A candidate
is telemetry, not a charger-finish permission.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from enum import Enum
import math
import statistics


class TrialMode(str, Enum):
    CC = "cc"
    CV = "cv"


@dataclass(frozen=True)
class HybridDeltaTrialRecipe:
    """Versioned tuneable experimental profile; not production charger policy."""
    schema_version: int = 1
    enabled: bool = True
    window_seconds: float = 300.0
    trend_seconds: float = 900.0
    sustained_seconds: float = 900.0
    max_gap_seconds: float = 120.0
    min_samples_per_window: int = 5
    cc_delta_abs_v: float = 0.10
    cc_delta_relative: float = 0.005
    cv_delta_abs_a: float = 0.03
    cv_delta_relative: float = 0.30
    # A small falling/rising slope suffices; absolute delta is the primary floor.
    cc_min_slope_v_per_min: float = 0.001
    cv_min_slope_a_per_min: float = 0.001

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("unsupported hybrid Delta trial schema")
        for name in ("window_seconds", "trend_seconds", "sustained_seconds",
                     "max_gap_seconds"):
            if not 0 < getattr(self, name) < 86400:
                raise ValueError(name)
        if self.trend_seconds < self.window_seconds or self.sustained_seconds < self.window_seconds:
            raise ValueError("duration shorter than median window")
        if self.min_samples_per_window < 3:
            raise ValueError("need at least 3 samples/window")
        for name in ("cc_delta_abs_v", "cc_delta_relative", "cv_delta_abs_a",
                     "cv_delta_relative", "cc_min_slope_v_per_min", "cv_min_slope_a_per_min"):
            if not math.isfinite(getattr(self,name)) or getattr(self,name) < 0:
                raise ValueError(name)


@dataclass(frozen=True)
class HybridDeltaTrialEvent:
    timestamp_s: float
    mode: TrialMode
    status: str  # warming / tracking / qualifying / candidate
    metric: str
    reference: float | None
    smoothed: float | None
    delta: float | None
    threshold: float | None
    slope_per_min: float | None
    sustained_s: float
    eligible_to_stop: bool = False


class HybridDeltaTrial:
    """Bounded, mode-aware shadow detector. It never calls a charger interface."""

    def __init__(self, recipe: HybridDeltaTrialRecipe | None = None):
        self.recipe = recipe or HybridDeltaTrialRecipe()
        self.reset()

    def reset(self):
        self._mode: TrialMode | None = None
        self._last_t: float | None = None
        self._values: deque[tuple[float, float]] = deque()
        self._medians: deque[tuple[float, float]] = deque()
        self._reference: float | None = None
        self._qualify_since: float | None = None
        self._candidate_emitted = False
        self._reset_count = getattr(self,"_reset_count",0) + 1

    @property
    def reset_count(self) -> int:
        return self._reset_count

    def observe(self, timestamp_s: float, mode: str | TrialMode, voltage_v: float,
                current_a: float, temp_c: float | None = None) -> HybridDeltaTrialEvent:
        if not self.recipe.enabled:
            raise ValueError("trial disabled")
        mode = TrialMode(mode)
        vals=(timestamp_s, voltage_v, current_a)
        if not all(math.isfinite(x) for x in vals) or timestamp_s < 0 or not 0 < voltage_v <= 30 or not 0 <= current_a <= 100:
            raise ValueError("invalid telemetry; caller must reset on invalid telemetry")
        if temp_c is not None and not math.isfinite(temp_c):
            raise ValueError("invalid temperature")
        if self._last_t is not None and timestamp_s <= self._last_t:
            raise ValueError("non-increasing timestamp; no stale sample accepted")
        if self._mode != mode or (self._last_t is not None and timestamp_s - self._last_t > self.recipe.max_gap_seconds):
            self.reset()
        self._mode=mode
        self._last_t=timestamp_s
        metric="voltage_v" if mode is TrialMode.CC else "current_a"
        value=voltage_v if mode is TrialMode.CC else current_a
        self._values.append((timestamp_s,value))
        while self._values and self._values[0][0] < timestamp_s - self.recipe.window_seconds:
            self._values.popleft()
        window_span=timestamp_s - self._values[0][0]
        if len(self._values)<self.recipe.min_samples_per_window or window_span < self.recipe.window_seconds*0.8:
            return HybridDeltaTrialEvent(timestamp_s,mode,"warming",metric,None,None,None,None,None,0.0)
        smooth=statistics.median(x for _,x in self._values)
        self._medians.append((timestamp_s,smooth))
        while self._medians and self._medians[0][0] < timestamp_s - 3*self.recipe.trend_seconds:
            self._medians.popleft()
        if self._reference is None:
            self._reference=smooth
        if mode is TrialMode.CC and smooth > self._reference:
            self._reference=smooth
            self._qualify_since=None
        elif mode is TrialMode.CV and smooth < self._reference:
            self._reference=smooth
            self._qualify_since=None
        reference=self._reference
        delta=(reference-smooth) if mode is TrialMode.CC else (smooth-reference)
        threshold=(max(self.recipe.cc_delta_abs_v,abs(reference)*self.recipe.cc_delta_relative)
                   if mode is TrialMode.CC
                   else max(self.recipe.cv_delta_abs_a,abs(reference)*self.recipe.cv_delta_relative))
        history=[(t,v) for t,v in self._medians if t>=timestamp_s-self.recipe.trend_seconds]
        trend_span=history[-1][0]-history[0][0]
        slope=None
        if len(history)>=3 and trend_span>=0.8*self.recipe.trend_seconds:
            # Median of first and last 20% suppresses brief spikes.
            count=max(1,len(history)//5)
            slope=(statistics.median(v for _,v in history[-count:])-
                   statistics.median(v for _,v in history[:count]))/trend_span*60
        direction_ok=(slope is not None and (
            slope <= -self.recipe.cc_min_slope_v_per_min if mode is TrialMode.CC
            else slope >= self.recipe.cv_min_slope_a_per_min))
        qualifying=delta>=threshold and direction_ok
        if qualifying:
            if self._qualify_since is None:
                self._qualify_since=timestamp_s
        else:
            self._qualify_since=None
        duration=(timestamp_s-self._qualify_since if self._qualify_since is not None else 0.0)
        candidate=duration>=self.recipe.sustained_seconds
        status=("candidate" if candidate else "qualifying" if qualifying else "tracking")
        if candidate:
            self._candidate_emitted=True
        return HybridDeltaTrialEvent(timestamp_s,mode,status,metric,reference,smooth,
                                     delta,threshold,slope,duration,False)
