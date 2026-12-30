from dataclasses import asdict
from .models import timestamp
from .tools import Diagnostics


def hypothesis(name, support, contradict, action, rationale):
    return {'name': name, 'status': 'supported' if support and not contradict else
            'mixed' if support and contradict else 'contradicted' if contradict else 'unverified',
            'evidence_ids': list(dict.fromkeys(e.id for e in support)),
            'contradiction_ids': list(dict.fromkeys(e.id for e in contradict)),
            'next_action': action, 'rationale': rationale}


def investigate(incident):
    tools = Diagnostics(incident)
    deploys = tools.query('deploy')
    logs = tools.query('log')
    alerts = tools.query('alert')
    _, retry_spike, retry_normal = tools.compare_metric('retry_rate', .1)
    _, cpu_spike, cpu_normal = tools.compare_metric('cpu_utilization', .9)
    _, pool_spike, pool_normal = tools.compare_metric('db_pool_utilization', .95)
    _, error_spike, _ = tools.compare_metric('error_rate', .05)
    start = timestamp(incident.started_at)
    recent_deploys = [e for e in deploys if timestamp(e.time) <= start and e.service == incident.service]
    deploy_failures = [
        e for e in logs
        if e.name in {'schema_mismatch', 'config_error'} and e.service == incident.service
        and any(timestamp(deploy.time) <= timestamp(e.time) for deploy in recent_deploys)
    ]
    upstreams = [e for e in logs if e.name in {'upstream_timeout', 'breaker_open'}]
    db_logs = [e for e in logs if e.name in {'connection_pool_timeout', 'db_connection_rejected'}]
    cpu_logs = [e for e in logs if e.name in {'cpu_throttled', 'queue_saturated'}]
    restored = [e for e in logs if e.name == 'rollback_recovered'
                and e.service == incident.service and timestamp(e.time) >= start]
    hypotheses = [
        hypothesis('Recent rollout introduced a regression', recent_deploys + deploy_failures if recent_deploys and deploy_failures else [], [],
                   'Compare deployment configuration with the last known good version and stage a rollback.',
                   'Requires both a preceding rollout and explicit regression errors; temporal proximity alone is insufficient.'),
        hypothesis('Upstream degradation triggered retry amplification', upstreams + retry_spike if upstreams and retry_spike else [], retry_normal,
                   'Check the failing upstream and reduce retry amplification; inspect circuit-breaker recovery.',
                   'Requires timeout/breaker logs alongside elevated retry rate.'),
        hypothesis('Database connection pool saturation', db_logs + pool_spike if db_logs and pool_spike else [], pool_normal,
                   'Inspect connection acquisition latency and long-running transactions.',
                   'Requires connection acquisition errors alongside high pool utilization.'),
        hypothesis('Resource saturation caused request backlog', cpu_logs + cpu_spike if cpu_logs and cpu_spike else [], cpu_normal,
                   'Inspect CPU throttling, queue depth and autoscaling limits.',
                   'Requires saturation logs alongside high observed CPU utilization.'),
    ]
    supported = [h for h in hypotheses if h['status'] == 'supported']
    return {'title': incident.title, 'service': incident.service, 'started_at': incident.started_at,
            'impact': {'evidence_ids': [e.id for e in alerts + error_spike],
                       'summary': 'Elevated error rate observed.' if error_spike else 'Error rate impact not established.'},
            'timeline': [asdict(e) for e in incident.events], 'hypotheses': hypotheses,
            'assessment': 'Potential contributing factors: ' + '; '.join(h['name'] for h in supported) if supported else 'No hypothesis has sufficient evidence in the supplied snapshot.',
            'recovery': {'evidence_ids': [e.id for e in restored], 'summary': 'Rollback recovery logged.' if restored else 'Recovery not established in the supplied data.'},
            'diagnostics': tools.calls,
            'limitations': ['Observational evidence cannot establish causation.', 'All diagnostics use the uploaded snapshot; no live production actions are performed.']}
