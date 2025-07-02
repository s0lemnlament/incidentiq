import io
import json
from unittest.mock import patch
from pathlib import Path
import unittest
from incidentiq.ai import ModelError, draft, validate_observations
from incidentiq.investigate import investigate
from incidentiq.models import Incident, InputError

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
