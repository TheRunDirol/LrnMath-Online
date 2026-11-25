from datetime import datetime,timedelta

RETAKE_DELAY=timedelta(hours=12)

def seconds_until_retake(finished_at: str, now: datetime | None=None) -> int:
    if not finished_at:return 0
    finished=datetime.fromisoformat(finished_at)
    now=now or datetime.now(finished.tzinfo)
    if finished.tzinfo and now.tzinfo is None: now=now.astimezone(finished.tzinfo)
    if finished.tzinfo is None and now.tzinfo: now=now.replace(tzinfo=None)
    return max(0,int((finished+RETAKE_DELAY-now).total_seconds()))

def grade_for(correct:int,total:int,scale=None)->int:
    """Configurable five-grade scale represented as minimum percentage per grade."""
    if total<=0:return 2
    scale=scale or {"5":85,"4":70,"3":50,"2":0}
    percent=correct*100/total
    for grade in (5,4,3,2):
        if percent>=float(scale.get(str(grade),101)):return grade
    return 2
