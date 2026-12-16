FROM python:3.12-slim
RUN pip install --no-cache-dir paho-mqtt==2.1.0 jsonschema==4.23.0 PyYAML==6.0.2 fastapi==0.115.6 uvicorn==0.34.0 websockets==14.1
WORKDIR /app
COPY unified /app/unified
COPY gateway /app/gateway
ENV PYTHONUNBUFFERED=1 PROJECT_ROOT=/project
CMD ["python", "-m", "gateway.app"]
