# Test image: Python, Selenium and a headless Chromium browser.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends chromium chromium-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tests
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./

ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
USER 1000

CMD ["pytest", "-v", "-p", "no:cacheprovider", "--junitxml=/reports/results.xml", "--html=/reports/report.html", "--self-contained-html"]
