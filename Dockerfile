FROM python:3.15-slim
RUN useradd -r -u 10001 -m appuser
WORKDIR /app
COPY clearsip ./clearsip
COPY manifest ./manifest
COPY schemas ./schemas
USER appuser
EXPOSE 8798
CMD ["python3", "-m", "clearsip.cli", "serve", "--host", "0.0.0.0", "--port", "8798"]
