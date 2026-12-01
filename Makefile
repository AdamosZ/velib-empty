.PHONY: install snapshot analyze test
install:
	pip install -e ".[dev]"
snapshot:
	PYTHONPATH=src python -m velib_empty.snapshot
analyze:
	PYTHONPATH=src python -m velib_empty.analyze
test:
	pytest -q
