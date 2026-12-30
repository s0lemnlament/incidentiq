import argparse
import json
from pathlib import Path
from .models import Incident, InputError
from .investigate import investigate
from .reporting import render_handoff
from .ai import draft, ModelError


def main():
    parser = argparse.ArgumentParser(description='Investigate an incident snapshot')
    parser.add_argument('file', type=Path)
    parser.add_argument('--ai', action='store_true', help='send snapshot to OpenAI for additional hypotheses')
    parser.add_argument('--format', choices=('json', 'text'), default='json', help='report output format')
    args = parser.parse_args()
    try:
        incident = Incident.load(args.file)
        report = investigate(incident)
        if args.ai:
            report['ai_draft'] = draft(report, incident)
    except (InputError, ModelError) as exc:
        parser.error(str(exc))
    print(render_handoff(report) if args.format == 'text' else json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
