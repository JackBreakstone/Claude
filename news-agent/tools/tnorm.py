import datetime, re
def utc(s):
    if not s: return None
    s = s.strip()
    try:
        d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except Exception:
        m = re.match(r'(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)', s)
        if not m: return None
        d = datetime.datetime.fromisoformat(m.group(1) + 'T' + m.group(2))
    if d.tzinfo is None: d = d.replace(tzinfo=datetime.timezone.utc)
    return d.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M')
def msk(s):
    u = utc(s)
    if not u: return None
    d = datetime.datetime.fromisoformat(u) + datetime.timedelta(hours=3)
    return d.strftime('%d.%m %H.%M')
