FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir PyYAML==6.0.2
COPY provision.py catalog.json ./
CMD ["python", "-u", "provision.py"]
