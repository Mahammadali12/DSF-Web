PY := .venv/bin/python
export UV_CACHE_DIR := $(CURDIR)/build/uv-cache
.PHONY: setup inventory build test compare serve
setup:
	uv venv --python 3.13 .venv
	uv pip install -r requirements.txt
inventory:
	$(PY) tools/hash_files.py
	$(PY) tools/inventory.py
build:
	$(PY) tools/codec.py
	$(PY) tools/lift.py
	$(PY) tools/cold.py
test: build
	$(PY) tests/oracle.py
	node tests/diff.mjs
	node tests/regions.mjs
	node tests/cold.mjs
	node tests/runtime.mjs
compare: test
	node tests/compare.mjs
serve: build
	$(PY) server.py
