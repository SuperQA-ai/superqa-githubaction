# The base image and every package are pinned, so a release always runs the same code.
FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt /opt/superqa-action/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --root-user-action=ignore \
    --only-binary :all: --require-hashes -r /opt/superqa-action/requirements.txt

COPY main.py /opt/superqa-action/main.py
COPY superqa /opt/superqa-action/superqa

# -E and -s, and running a file instead of a module: Python never loads code
# from the checked-out repository or from the workflow's own PYTHONPATH.
ENTRYPOINT ["python", "-E", "-s", "/opt/superqa-action/main.py"]
