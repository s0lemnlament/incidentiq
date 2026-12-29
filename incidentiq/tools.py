"""Bounded, read-only diagnostics over the supplied incident snapshot."""
from datetime import timedelta
from .models import InputError, timestamp


class Diagnostics:
    def __init__(self, incident):
        self.incident = incident
        self.calls = []

    def query(self, kind, name=None, before_minutes=20, after_minutes=60):
        if kind not in ('log', 'metric', 'deploy', 'alert'):
            raise InputError('unknown diagnostic event kind')
        if any(type(minutes) is not int or not 0 <= minutes <= 1440
               for minutes in (before_minutes, after_minutes)):
            raise InputError('diagnostic windows must be between zero and 1440 minutes')
        start = timestamp(self.incident.started_at)
        lower = start - timedelta(minutes=before_minutes)
        upper = start + timedelta(minutes=after_minutes)
        events = [e for e in self.incident.events
                  if e.kind == kind and (name is None or e.name == name)
                  and (e.service == self.incident.service or f"affected_service={self.incident.service}" in e.tags)
                  and lower <= timestamp(e.time) <= upper]
        self.calls.append({'tool': 'query', 'kind': kind, 'name': name,
                           'before_minutes': before_minutes, 'after_minutes': after_minutes,
                           'evidence_ids': [e.id for e in events]})
        return events

    def compare_metric(self, name, threshold):
        rows = self.query('metric', name)
        baseline = [e for e in rows if timestamp(e.time) < timestamp(self.incident.started_at)]
        during = [e for e in rows if timestamp(e.time) >= timestamp(self.incident.started_at)]
        hits = [e for e in during if e.value >= threshold]
        self.calls.append({'tool': 'compare_metric', 'name': name,
                           'threshold': threshold, 'baseline_ids': [e.id for e in baseline],
                           'evidence_ids': [e.id for e in hits]})
        normal = during if during and not hits else []
        return baseline, hits, normal
