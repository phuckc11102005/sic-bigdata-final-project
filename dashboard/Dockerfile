FROM python:3.10-slim

WORKDIR /app

COPY requirements-dashboard.txt /app/requirements-dashboard.txt
RUN python -m pip install --no-cache-dir -r /app/requirements-dashboard.txt

COPY dashboard /app/dashboard
COPY tests/test_dashboard_data.py /app/tests/test_dashboard_data.py

ENV PYTHONPATH=/app/dashboard
EXPOSE 8501
