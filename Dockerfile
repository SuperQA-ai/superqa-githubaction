# The base image and every package are pinned, so a release always runs the same code.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt /opt/superqa-action/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore \
    --only-binary :all: --require-hashes -r /opt/superqa-action/requirements.txt

COPY main.py /opt/superqa-action/main.py
COPY superqa /opt/superqa-action/superqa

# -E and -s, and running a file instead of a module: Python never loads code
# from the checked-out repository or from the workflow's own PYTHONPATH.
ENTRYPOINT ["python", "-E", "-s", "/opt/superqa-action/main.py"]
