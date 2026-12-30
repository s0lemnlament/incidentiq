import io
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from incidentiq.cli import main
from incidentiq.investigate import investigate
from incidentiq.models import Incident
from incidentiq.reporting import render_handoff

SCENARIO = Path(__file__).resolve().parents[1] / 'scenarios/upstream_failure.json'


class ReportingTests(unittest.TestCase):
    def test_handoff_includes_references_and_limitations(self):
        text = render_handoff(investigate(Incident.load(SCENARIO)))
        self.assertIn('[supported] Upstream degradation', text)
        self.assertIn('l1', text)
        self.assertIn('m3', text)
        self.assertIn('Observational evidence cannot establish causation.', text)

    def test_cli_text_format(self):
        stream = io.StringIO()
        with patch('sys.argv', ['incidentiq', str(SCENARIO), '--format', 'text']), redirect_stdout(stream):
            main()
        self.assertIn('Hypotheses', stream.getvalue())
        self.assertIn('Next diagnostic', stream.getvalue())
