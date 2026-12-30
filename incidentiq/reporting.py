"""Plain-text incident handoff suitable for a ticket or postmortem."""


def render_handoff(report):
    lines = [
        report['title'],
        f"Service: {report['service']}",
        f"Started: {report['started_at']}",
        '',
        'Impact',
        report['impact']['summary'],
        f"Evidence: {', '.join(report['impact']['evidence_ids']) or 'none'}",
        '',
        'Assessment',
        report['assessment'],
        '',
        'Hypotheses',
    ]
    for item in report['hypotheses']:
        lines.extend([
            f"- [{item['status']}] {item['name']}",
            f"  Supporting evidence: {', '.join(item['evidence_ids']) or 'none'}",
            f"  Contradictions: {', '.join(item['contradiction_ids']) or 'none'}",
            f"  Next diagnostic: {item['next_action']}",
        ])
    lines.extend(['', 'Recovery', report['recovery']['summary'],
                  f"Evidence: {', '.join(report['recovery']['evidence_ids']) or 'none'}",
                  '', 'Limitations'])
    lines.extend(f'- {limitation}' for limitation in report['limitations'])
    if report.get('ai_draft'):
        lines.extend(['', 'AI-assisted observations (review required)'])
        for item in report['ai_draft']['observations']:
            lines.extend([f"- {item['hypothesis']}", f"  Evidence: {', '.join(item['evidence_ids'])}",
                          f"  Next diagnostic: {item['next_diagnostic']}"])
    return '\n'.join(lines)
