# Build from the repository root: sh ml/weights/fetch_second_look.sh && docker build -f backend/Dockerfile .
FROM python:3.12-slim
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 app
COPY backend/app app
COPY ml/weights/rfdetr_small_mixed.int8.onnx ml/weights/rfdetr_small_mixed.meta.json ml/weights/clip_vit_b16_vision.int8.onnx /srv/ml/weights/
ARG RELEASE=dev
ENV RELEASE=$RELEASE PYTHONUNBUFFERED=1 PORT=8000
USER app
EXPOSE 8000
HEALTHCHECK --start-period=40s CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/ready')"
# FORWARDED_ALLOW_IPS must name the load balancer, or every caller shares its address in the rate limits.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --no-access-log"]
