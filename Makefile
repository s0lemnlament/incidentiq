.PHONY: run test

run:
	uv run uvicorn incidentiq.web:app

test:
	uv run python -m unittest discover -s tests -v
