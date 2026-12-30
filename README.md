# IncidentIQ

When several alerts fire simultaneously, on-call engineers must reconstruct a timeline, correlate releases with failures, and distinguish plausible causes from confirmed facts. IncidentIQ prepares an evidence-linked investigation from logs, metrics, alarms and deployment records. It also suggests the next read-only diagnostic to perform.

## Run locally

Python 3.12 or later and [uv](https://docs.astral.sh/uv/) are required. The offline workflow uses FastAPI and does not require API keys.

```sh
uv sync
uv run uvicorn incidentiq.web:app
```

Open <http://127.0.0.1:8000>. Pick a scenario, review its evidence and download the report, or upload your own incident JSON. The UI runs locally and performs no network calls for analysis. Limit uploads to 2 MB.

For automation, run the CLI and redirect its structured JSON output:

```sh
uv run python -m incidentiq.cli scenarios/upstream_failure.json > report.json
```

To generate a plain-text handoff with hypotheses, evidence identifiers and next diagnostics, use:

```sh
uv run python -m incidentiq.cli scenarios/upstream_failure.json --format text > handoff.txt
```

Or launch the UI in a container:

```sh
docker build -t incidentiq .
docker run --rm -p 127.0.0.1:8000:8000 incidentiq
```

## Investigate a scenario

The included data is synthetic and was designed to exercise three common incidents:

| Scenario | Example evidence | Expected finding |
| --- | --- | --- |
| Upstream failure | Timeout log, breaker-open log, retry-rate spike | Upstream degradation and retry amplification |
| Deployment regression | Rollout, schema mismatch, elevated errors, rollback | A plausible rollout regression with recovery logged |
| Pool exhaustion | Connection acquisition timeout, full connection pool | Database pool saturation |

For example, the upstream scenario contains a 42% retry rate and an explicit upstream timeout, identified by `m3` and `l1`. The supported hypothesis links directly to the source events. Missing evidence leaves other hypotheses unverified. Low observed metric samples can contradict a hypothesis.

## Optional AI-assisted exploration

The deterministic investigator tests known hypotheses. With explicit opt-in, an LLM proposes additional hypotheses and requests narrowly scoped diagnostic queries. It receives the incident snapshot, so only use data appropriate to share with the configured provider.

```sh
export OPENAI_API_KEY=...
uv run python -m incidentiq.cli scenarios/upstream_failure.json --ai
```

`OPENAI_MODEL` defaults to `gpt-4o-mini`. The LLM response must be structured JSON containing existing evidence IDs, a hypothesis and a read-only query on the snapshot. IncidentIQ validates the references, executes the queries locally and records matching evidence. AI observations remain reviewable hypotheses, and no remediation commands are executed. This mode requires provider access and was designed for further exploratory triage.

## Input format

```json
{
  "title": "Gateway availability incident",
  "service": "checkout-gateway",
  "started_at": "2026-07-27T14:00:00Z",
  "events": [
    {
      "id": "m1",
      "time": "2026-07-27T14:01:00Z",
      "service": "checkout-gateway",
      "kind": "metric",
      "name": "error_rate",
      "detail": "5xx fraction over one minute",
      "value": 0.19
    }
  ]
}
```

Event kinds are `log`, `metric`, `alert`, and `deploy`. All timestamps require timezones and event IDs must be unique. For a metric, supply a finite numeric value. The built-in rules expect normalized ratios (0–1) for `error_rate`, `retry_rate`, `cpu_utilization`, and `db_pool_utilization`. Events from a dependency may be scoped to the primary service using the tag `affected_service=checkout-gateway`. See the scenario files for matching log names. Import adapters can normalize vendor exports into this format.

## Architecture

```text
Incident JSON -> validated chronological events
                    |                         |
                    v                         v
       read-only diagnostic queries       timeline
                    |
       hypothesis checks + evidence IDs
                    |
         optional AI query + trace
                    |
           structured postmortem
```

IncidentIQ accepts normalized telemetry exports from any source. The UI and API are built with FastAPI; interactive API documentation is available at `/docs`.

## Test

```sh
uv run python -m unittest discover -s tests -v
```

## Limitations

- The system evaluates a bounded incident snapshot; it does not connect to production systems or establish root cause conclusively.
- It does not include live OpenTelemetry or Prometheus ingestion. Export and normalize telemetry before analysis.
- Built-in thresholds are demonstration defaults; service SLOs and metric semantics should inform production thresholds.
- The UI is a single-user local review tool without authentication. Model hypotheses need investigator review.
