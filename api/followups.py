"""Date windows are calendar dates in WIB, after the manager scopes access."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def build_followups(leads, now=None):
    today = (now or datetime.now(ZoneInfo('Asia/Jakarta'))).astimezone(ZoneInfo('Asia/Jakarta')).date()
    groups = {key: [] for key in ('overdue', 'today', 'upcoming', 'onboarding')}
    for lead in leads:
        if lead.status.value in ('Lost', 'Unqualified'):
            continue
        item = {k: getattr(lead, k) for k in ('lead_id', 'company_name', 'contact_name', 'owner', 'next_action')}
        item.update(next_follow_up=lead.next_follow_up.isoformat() if lead.next_follow_up else None,
                    onboarding_date=lead.onboarding_date.isoformat() if lead.onboarding_date else None)
        follow = lead.next_follow_up
        if follow:
            if follow < today: groups['overdue'].append(item)
            elif follow == today: groups['today'].append(item)
            elif follow <= today + timedelta(days=7): groups['upcoming'].append(item)
        if lead.onboarding_date and today <= lead.onboarding_date <= today + timedelta(days=30):
            groups['onboarding'].append(item)
    for key, rows in groups.items():
        rows.sort(key=lambda r: (r['onboarding_date'] if key == 'onboarding' else r['next_follow_up'], r['company_name']))
    return {'as_of': today.isoformat(), 'time_zone': 'Asia/Jakarta', 'groups': groups}
