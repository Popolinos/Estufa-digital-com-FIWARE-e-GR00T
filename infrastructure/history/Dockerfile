# PEL 220 - Internet das Coisas e Gêmeos Digitais | API de histórico para o gêmeo digital
#   docker compose up -d --build historico   ·   http://localhost:8090/v1/series?minutos=15
FROM python:3.12-slim

WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.115.6 "uvicorn[standard]==0.34.0" PyMySQL==1.1.1

COPY historico.py ./

EXPOSE 8090
CMD ["python", "-u", "historico.py"]
