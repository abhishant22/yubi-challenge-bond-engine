PY ?= python
export PYTHONPATH := src

.PHONY: run test serve install docker

install:
	$(PY) -m pip install -q -r requirements.txt

# ONE COMMAND: install pinned deps, price the sample data end-to-end, self-verify, print benchmark
run: install
	$(PY) -m bondengine.evaluate

test:
	$(PY) -m pytest -q

serve:
	$(PY) -m bondengine

docker:
	docker build -t bond-engine . && docker run --rm bond-engine
