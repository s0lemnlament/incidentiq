import argparse
import json
from pathlib import Path
from .models import Incident, InputError
from .investigate import investigate


def main():
    parser = argparse.ArgumentParser(description='Investigate an incident snapshot')
    parser.add_argument('file', type=Path)
    args = parser.parse_args()
    try:
        report = investigate(Incident.load(args.file))
    except InputError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
