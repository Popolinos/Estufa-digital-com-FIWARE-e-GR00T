FROM python:3.12-slim
RUN pip install --no-cache-dir matplotlib==3.10.8 reportlab==4.4.10
ENV MPLBACKEND=Agg MPLCONFIGDIR=/tmp/matplotlib PYTHONDONTWRITEBYTECODE=1
WORKDIR /artigo
