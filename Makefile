PY ?= python3
export PYTHONPATH := src

.PHONY: run test docker-run sample audit-sample site

# One command: end-to-end run on sample evaluation data (stdlib only, ~10-40 s)
run:
	$(PY) -m covenant demo --out results

# Unit + invariant + property tests (needs: pip install -r requirements.txt)
test:
	$(PY) -m pytest

# Same as `run` inside the pinned container; reports land in ./results
docker-run:
	docker build -t covenant . && docker run --rm -v "$(CURDIR)/results:/app/results" covenant

# Regenerate the sample JSONL traffic
sample:
	$(PY) -m covenant generate --calls 200 --out data/sample_calls.jsonl

# Audit a JSONL file (exit code 2 if any critical finding)
audit-sample:
	$(PY) -m covenant audit --input data/sample_calls.jsonl --out results/sample_findings.jsonl

# Refresh the deployable live-demo page (Vercel / any static host serves ./site)
site: run
	mkdir -p site
	cp results/dashboard.html site/index.html
