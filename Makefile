VENV := analysis/.venv
PY := $(VENV)/bin/python

.PHONY: setup test web-install web-build lists download reproduce web-dev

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

lists:  ## build the satellite lists (first run needs Space-Track credentials in .env; then cached)
	cd analysis && .venv/bin/python -m perigee.satlists

download:  ## download + cache TLEs and decay messages (throttled; skips anything already cached)
	cd analysis && .venv/bin/python -m perigee.download

reproduce:  ## re-run the whole analysis from cached data (~20 min: MSIS density tables dominate)
	cd analysis && .venv/bin/python -m perigee.phase1
	cd analysis && .venv/bin/python -m perigee.feb2022
	cd analysis && .venv/bin/python -m perigee.phase34
	cd analysis && .venv/bin/python -m perigee.phase4
	cd analysis && .venv/bin/python -m perigee.export

web-dev:
	cd web && npm run dev
