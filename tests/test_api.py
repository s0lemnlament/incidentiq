import json
from pathlib import Path
import unittest
from fastapi.testclient import TestClient
from incidentiq.web import app, MAX_UPLOAD

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_ui_and_scenarios(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('IncidentIQ', response.text)
        self.assertEqual(self.client.get('/static/app.js').status_code, 200)
        self.assertEqual(self.client.get('/static/app.css').status_code, 200)
        self.assertEqual(len(self.client.get('/api/scenarios').json()), 3)
        report = self.client.get('/api/scenarios/upstream_failure').json()
        self.assertEqual(report['hypotheses'][1]['status'], 'supported')
        self.assertEqual(self.client.get('/api/scenarios/absent').status_code, 404)

    def test_upload_and_validation(self):
        data = json.loads((SCENARIOS / 'pool_exhaustion.json').read_text())
        response = self.client.post('/api/investigate', json=data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['hypotheses'][2]['status'], 'supported')
        self.assertEqual(self.client.post('/api/investigate', json={}).status_code, 400)
        self.assertEqual(self.client.post('/api/investigate', content=b'x' * (MAX_UPLOAD + 1)).status_code, 413)

    def test_openapi_upload_schema(self):
        doc = self.client.get('/openapi.json').json()
        schema = doc['paths']['/api/investigate']['post']['requestBody']['content']['application/json']['schema']
        self.assertIn('id', schema['properties']['events']['items']['properties'])

    def test_duplicate_json_keys_are_rejected(self):
        response = self.client.post('/api/investigate', content=b'{"title":"one","title":"two"}')
        self.assertEqual(response.status_code, 400)
        self.assertIn('duplicate JSON field', response.json()['error'])
