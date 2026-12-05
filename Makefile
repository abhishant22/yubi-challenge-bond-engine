PY ?= python
export PYTHONPATH := src

.PHONY: run test serve install docker

install:
	$(PY) -m pip install -r requirements.txt

# ONE COMMAND: price the sample data end-to-end, self-verify invariants, print benchmark
run:
	$(PY) -m bondengine.evaluate

test:
	$(PY) -m pytest -q

serve:
	$(PY) -m bondengine

docker:
	docker build -t bond-engine . && docker run --rm bond-engine
