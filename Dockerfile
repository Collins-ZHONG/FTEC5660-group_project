FROM python:3.11-slim
WORKDIR /researchfit
COPY apps/api/requirements.txt /tmp/researchfit-requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/researchfit-requirements.txt
COPY apps/api/app apps/api/app
COPY apps/web apps/web
COPY data/profs_original data/profs_original
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-m", "uvicorn", "apps.api.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
