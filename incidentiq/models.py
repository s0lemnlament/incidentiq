from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from typing import Optional, Tuple
import json
from pathlib import Path


class InputError(ValueError):
    pass


def parse_snapshot_json(content):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InputError(f'duplicate JSON field: {key}')
            result[key] = value
        return result

    return json.loads(content, object_pairs_hook=unique_fields)


def timestamp(value):
    if not isinstance(value, str):
        raise InputError('timestamp must be an ISO 8601 string')
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise InputError(f'invalid timestamp: {value}') from exc
    if parsed.tzinfo is None:
        raise InputError('timestamps require an explicit timezone')
    return parsed


@dataclass(frozen=True)
class Event:
    id: str
    time: str
    service: str
    kind: str
    name: str
    detail: str
    value: Optional[float] = None
    tags: Tuple[str, ...] = ()

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict):
            raise InputError('each event must be an object')
        allowed = {'id', 'time', 'service', 'kind', 'name', 'detail', 'value', 'tags'}
        if set(raw) - allowed:
            raise InputError(f'unknown event fields: {sorted(set(raw) - allowed)}')
        for field in ('id', 'time', 'service', 'kind', 'name', 'detail'):
            if not isinstance(raw.get(field), str) or not raw[field].strip():
                raise InputError(f'event {field} must be a non-empty string')
        timestamp(raw['time'])
        if raw['kind'] not in {'log', 'metric', 'alert', 'deploy'}:
            raise InputError(f'unknown event kind: {raw["kind"]}')
        value = raw.get('value')
        if raw['kind'] == 'metric':
            try:
                valid_metric = type(value) in (int, float) and isfinite(value)
            except OverflowError:
                valid_metric = False
            if not valid_metric:
                raise InputError('metric events require a finite numeric value')
            if raw['name'] in {'error_rate', 'retry_rate', 'cpu_utilization', 'db_pool_utilization'} and not 0 <= value <= 1:
                raise InputError('ratio metrics must be between zero and one')
        if raw['kind'] != 'metric' and value is not None:
            raise InputError('only metric events may have a value')
        tags = raw.get('tags', [])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise InputError('tags must be a list of strings')
        return cls(**dict(raw, tags=tuple(tags)))


@dataclass(frozen=True)
class Incident:
    title: str
    service: str
    started_at: str
    events: Tuple[Event, ...]

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, dict):
            raise InputError('incident must be an object')
        allowed = {'title', 'service', 'started_at', 'events'}
        if set(raw) - allowed:
            raise InputError(f'unknown incident fields: {sorted(set(raw) - allowed)}')
        for field in ('title', 'service', 'started_at'):
            if not isinstance(raw.get(field), str) or not raw[field].strip():
                raise InputError(f'{field} must be a non-empty string')
        timestamp(raw['started_at'])
        if not isinstance(raw.get('events'), list) or not raw['events']:
            raise InputError('events must be a non-empty list')
        if len(raw['events']) > 10000:
            raise InputError('a maximum of 10,000 events is supported')
        events = tuple(sorted((Event.parse(e) for e in raw['events']), key=lambda e: timestamp(e.time)))
        if len({e.id for e in events}) != len(events):
            raise InputError('event ids must be unique')
        return cls(raw['title'], raw['service'], raw['started_at'], events)

    @classmethod
    def load(cls, path):
        try:
            return cls.parse(parse_snapshot_json(Path(path).read_text()))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise InputError(f'could not read incident: {exc}') from exc
