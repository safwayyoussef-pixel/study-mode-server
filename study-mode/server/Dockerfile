FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY study_mode study_mode
RUN useradd -m app && mkdir /data && chown app /data
USER app
ENV STUDY_MODE_DATA=/data
CMD ["python", "-m", "study_mode.server", "--http", "--host", "0.0.0.0"]
