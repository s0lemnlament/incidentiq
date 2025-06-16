FROM python:3.12-slim
WORKDIR /app
COPY incidentiq ./incidentiq
COPY scenarios ./scenarios
RUN useradd --create-home app
USER app
EXPOSE 8000
CMD ["python", "-m", "incidentiq.web", "--host", "0.0.0.0"]
