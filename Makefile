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

reproduce:  ## re-run the full pipeline from cached data (filled in from Phase 1 on)
	@echo "Pipeline not built yet (Phase 0 scaffold)."
