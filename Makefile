VENV := analysis/.venv
PY := $(VENV)/bin/python

.PHONY: setup test web-install web-build reproduce

setup:  ## create the Python environment and install the analysis package
	python3 -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e "analysis[dev]"

test:  ## run the unit tests
	cd analysis && .venv/bin/python -m pytest

web-install:
	cd web && npm install

web-build:
	cd web && npm run build

reproduce:  ## re-run the pipeline from cached data (Phase 1 so far)
	cd analysis && .venv/bin/python -m perigee.phase1
