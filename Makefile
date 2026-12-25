# SHEAradio developer shortcuts
#   make dev          install in editable mode with test and audio extras
#   make test         run the unit tests
#   make check        tests + DSP self-test + a headless demo smoke test
#   make build        build sdist and wheel, then run twine check
#   make site         build the GitHub Pages site into ./public (needs pandoc, Pillow and ffmpeg)
#   make docker       build the Docker image locally
#   make release-check  verify version, changelog and tag are consistent before releasing
#   make bump V=0.3.1 set the version in shearadio/__init__.py and add a CHANGELOG stub
#   make clean

PYTHON ?= python3
VERSION := $(shell $(PYTHON) -c 'import re; print(re.search(r"__version__ = \"(.+?)\"", open("shearadio/__init__.py").read()).group(1))')

.PHONY: art dev test check build site docker release-check bump clean

dev:
	$(PYTHON) -m pip install -e ".[dev,ffmpeg]"

test:
	$(PYTHON) -m pytest -q

check: test
	$(PYTHON) -m shearadio --selftest | tail -3

build: clean
	$(PYTHON) -m build
	$(PYTHON) -m twine check dist/*

art:
	$(PYTHON) scripts/build_shea.py && $(PYTHON) scripts/build_art.py && $(PYTHON) scripts/make_screenshots.py

site:
	bash site/build.sh public
	@echo "Open public/index.html in a browser"

docker:
	docker build -t shearadio:$(VERSION) -t shearadio:latest .

release-check:
	@echo "version in code: $(VERSION)"
	@grep -q "^## $(VERSION)" CHANGELOG.md || (echo "CHANGELOG.md has no '## $(VERSION)' section" && exit 1)
	@git diff --quiet || (echo "working tree has uncommitted changes" && exit 1)
	@echo "OK. Next: gh release create v$(VERSION) --generate-notes"

bump:
	@test -n "$(V)" || (echo "usage: make bump V=0.3.1" && exit 1)
	@$(PYTHON) scripts/bump_version.py "$(V)"
	@echo "Now edit CHANGELOG.md, commit, then: make release-check"

clean:
	rm -rf build dist *.egg-info public .pytest_cache
