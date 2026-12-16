FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends mosquitto openssl && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir paho-mqtt==2.1.0 jsonschema==4.23.0 PyYAML==6.0.2 matplotlib==3.10.0 Pillow==11.1.0
WORKDIR /project
