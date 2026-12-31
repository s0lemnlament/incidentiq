import io
import json
from unittest.mock import patch
from pathlib import Path
import unittest
from incidentiq.ai import ModelError, draft, validate_observations
from incidentiq.investigate import investigate
from incidentiq.models import Incident, InputError, parse_snapshot_json
from incidentiq.tools import Diagnostics

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'


class InvestigationTests(unittest.TestCase):
    def test_scenarios_support_expected_hypotheses(self):
        expected = {
            'upstream_failure': 'Upstream degradation triggered retry amplification',
            'deploy_regression': 'Recent rollout introduced a regression',
            'pool_exhaustion': 'Database connection pool saturation',
        }
        for scenario, name in expected.items():
            with self.subTest(scenario=scenario):
                report = investigate(Incident.load(SCENARIOS / f'{scenario}.json'))
                hypotheses = [h for h in report['hypotheses'] if h['status'] == 'supported']
                self.assertEqual([h['name'] for h in hypotheses], [name])
                ids = {e['id'] for e in report['timeline']}
                self.assertTrue(set(hypotheses[0]['evidence_ids']) <= ids)
                self.assertGreater(len(report['diagnostics']), 4)

    def test_missing_metric_does_not_confirm_cause(self):
        data = json.loads((SCENARIOS / 'upstream_failure.json').read_text())
        data['events'] = [e for e in data['events'] if e['name'] != 'retry_rate']
        report = investigate(Incident.parse(data))
        self.assertTrue(all(h['status'] != 'supported' for h in report['hypotheses']))

    def test_normal_metric_contradicts_hypothesis(self):
        data = json.loads((SCENARIOS / 'upstream_failure.json').read_text())
        for event in data['events']:
            if event['name'] == 'retry_rate':
                event['value'] = .01
        report = investigate(Incident.parse(data))
        matching = next(h for h in report['hypotheses'] if 'retry' in h['name'])
        self.assertEqual(matching['status'], 'contradicted')
        self.assertEqual(matching['contradiction_ids'], ['m3'])

    def test_unrelated_service_does_not_confirm(self):
        data = json.loads((SCENARIOS / 'upstream_failure.json').read_text())
        for event in data['events']:
            if event['kind'] == 'log':
                event['service'] = 'another-service'
        self.assertFalse(any(h['status'] == 'supported' for h in investigate(Incident.parse(data))['hypotheses']))

    def test_reject_duplicate_ids_and_timezone_free_dates(self):
        data = json.loads((SCENARIOS / 'upstream_failure.json').read_text())
        data['events'].append(data['events'][0])
        with self.assertRaisesRegex(InputError, 'unique'):
            Incident.parse(data)
        data['events'].pop()
        data['events'][0]['time'] = '2026-07-27T13:50:00'
        with self.assertRaisesRegex(InputError, 'timezone'):
            Incident.parse(data)

    def test_unrecognized_fields_and_out_of_range_ratios(self):
        data = json.loads((SCENARIOS / 'upstream_failure.json').read_text())
        data['unexpected'] = True
        with self.assertRaisesRegex(InputError, 'unknown incident fields'):
            Incident.parse(data)
        del data['unexpected']
        next(event for event in data['events'] if event['name'] == 'retry_rate')['value'] = 1.5
        with self.assertRaisesRegex(InputError, 'ratio metrics'):
            Incident.parse(data)
        with self.assertRaisesRegex(InputError, 'duplicate JSON field'):
            parse_snapshot_json('{"title":"one","title":"two"}')

    def test_diagnostic_window_rejects_negative_and_excessive_values(self):
        diagnostics = Diagnostics(Incident.load(SCENARIOS / 'upstream_failure.json'))
        for value in (-1, 1441, 1.5):
            with self.assertRaisesRegex(InputError, 'diagnostic windows'):
                diagnostics.query('log', before_minutes=value)
        with self.assertRaisesRegex(InputError, 'event kind'):
            diagnostics.query('unknown')
        self.assertEqual(diagnostics.calls, [])

    def test_deploy_errors_before_release_do_not_support_regression(self):
        data = json.loads((SCENARIOS / 'deploy_regression.json').read_text())
        for event in data['events']:
            if event['kind'] == 'log' and event['name'] in ('schema_mismatch', 'config_error'):
                event['time'] = '2026-09-10T09:01:00Z'
        report = investigate(Incident.parse(data))
        self.assertNotEqual(report['hypotheses'][0]['status'], 'supported')

    def test_preincident_recovery_is_not_incident_recovery(self):
        data = json.loads((SCENARIOS / 'deploy_regression.json').read_text())
        for event in data['events']:
            if event['name'] == 'rollback_recovered':
                event['time'] = '2026-09-10T09:04:00Z'
        report = investigate(Incident.parse(data))
        self.assertFalse(report['recovery']['evidence_ids'])

    def test_model_query_is_executed_against_snapshot(self):
        incident = Incident.load(SCENARIOS / 'upstream_failure.json')
        report = investigate(incident)
        content = {'observations': [{'hypothesis': 'Backend was unstable', 'evidence_ids': ['l1'],
                                    'next_diagnostic': 'Inspect upstream timeout logs',
                                    'query': {'kind': 'log', 'name': 'upstream_timeout'}}]}
        response = {'choices': [{'message': {'content': json.dumps(content)}}]}
        with patch.dict('os.environ', {'OPENAI_API_KEY': 'test-only'}):
            with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(response).encode())):
                result = draft(report, incident)
        self.assertEqual(result['observations'][0]['diagnostic_evidence_ids'], ['l1'])
        self.assertEqual(result['diagnostics'][0]['tool'], 'query')
        self.assertEqual(result['observations'][0]['verification'], 'review required')

    def test_model_output_with_invented_reference_is_rejected(self):
        payload = [{'hypothesis': 'queue full', 'evidence_ids': ['invented'],
                    'next_diagnostic': 'inspect logs', 'query': {'kind': 'log', 'name': None}}]
        with self.assertRaisesRegex(ModelError, 'unknown evidence'):
            validate_observations(payload, {'l1'})
        payload[0]['evidence_ids'] = ['l1']
        self.assertEqual(validate_observations(payload, {'l1'}), payload)
        payload[0]['query']['kind'] = 'shell'
        with self.assertRaisesRegex(ModelError, 'invalid diagnostic'):
            validate_observations(payload, {'l1'})


if __name__ == '__main__':
    unittest.main()
