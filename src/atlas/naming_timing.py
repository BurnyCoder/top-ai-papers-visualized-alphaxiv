"""Project remote responses and locally validated topic names from their own observed rates."""
from datetime import datetime, timedelta
import re


def estimate(start, end, completed, needed):
    """Extrapolate the measured count per wall-clock hour, conditional on that rate continuing."""
    seconds = (end - start).total_seconds()
    if seconds <= 0 or completed <= 0:
        return None
    rate = completed / seconds
    return dict(responses_per_hour=rate*3600,
                finish=(end+timedelta(seconds=max(0,needed)/rate)).isoformat(timespec="seconds"))


def validation_windows(history, snapshot, end, done, total):
    """Choose reports immediately before the three- and six-hour boundaries for this census."""
    if not history.is_file():
        return []
    cutoffs = {hours:end-timedelta(hours=hours) for hours in (3,6)}
    anchors = {}
    row = re.compile(r"^- (\S+) · "+re.escape(snapshot)+rf" · OpenAI Batch labels · (\d+)/{total}(?:\s|$)")
    with history.open(encoding="utf-8") as lines:
        for line in lines:
            match = row.match(line)
            if not match:
                continue
            stamp = datetime.fromisoformat(match[1])
            for hours, cutoff in cutoffs.items():
                if cutoff-timedelta(minutes=10) <= stamp <= cutoff and (hours not in anchors or stamp>anchors[hours][0]):
                    anchors[hours] = (stamp,int(match[2]))
    windows = []
    for hours in sorted(anchors):
        start, previous = anchors[hours]
        timing = estimate(start,end,done-previous,total-done)
        if timing:
            windows.append(dict(hours=hours,start=start.isoformat(),start_validated=previous,
                                validated_per_hour=timing["responses_per_hour"],finish=timing["finish"]))
    return windows
