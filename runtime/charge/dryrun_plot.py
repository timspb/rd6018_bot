"""Explicit offline-only U/I/T chart export for a synthetic scenario report."""
from __future__ import annotations

from pathlib import Path
from typing import Mapping


def plot_scenario(report: Mapping, path: str | Path) -> Path:
    if report.get('synthetic') is not True or report.get('physical_actuation') is not False:
        raise ValueError('refusing to plot an untrusted non-synthetic scenario report')
    samples = report.get('samples')
    if not isinstance(samples, list) or not samples:
        raise ValueError('no scenario samples to plot')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    points = [float(row['at_s']) / 60 for row in samples]
    fig, axes = plt.subplots(3,1,sharex=True,figsize=(10,7))
    try:
        for axis,field,label in zip(axes,('voltage_v','current_a','temperature_c'),
                                    ('Voltage (V)','Current (A)','Temperature (C)')):
            axis.plot(points,[float(row[field]) for row in samples])
            axis.set_ylabel(label)
            axis.grid(alpha=0.2)
        axes[-1].set_xlabel('Virtual time (minutes)')
        fig.suptitle('SYNTHETIC DRY RUN — not measured hardware')
        fig.tight_layout()
        target=Path(path)
        target.parent.mkdir(parents=True,exist_ok=True)
        fig.savefig(target,format='png',dpi=120)
        return target
    finally:
        plt.close(fig)
