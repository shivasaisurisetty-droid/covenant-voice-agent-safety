PY ?= python3
export PYTHONPATH := src

.PHONY: run test docker-run sample audit-sample

# One command: end-to-end run on sample evaluation data (stdlib only, ~10-40 s)
run:
	$(PY) -m voiceaudit demo --out results

# Unit + invariant + property tests (needs: pip install -r requirements.txt)
test:
	$(PY) -m pytest

# Same as `run` inside the pinned container; reports land in ./results
docker-run:
	docker build -t voiceaudit . && docker run --rm -v "$(CURDIR)/results:/app/results" voiceaudit

# Regenerate the sample JSONL traffic
sample:
	$(PY) -m voiceaudit generate --calls 200 --out data/sample_calls.jsonl

# Audit a JSONL file (exit code 2 if any critical finding)
audit-sample:
	$(PY) -m voiceaudit audit --input data/sample_calls.jsonl --out results/sample_findings.jsonl
