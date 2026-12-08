.PHONY: test manifest-validate manifest-migrate

test:
	python3 -m unittest discover -s tests -v

manifest-validate:
	python3 scripts/github-repository-bootstrap/manifest_state.py validate

manifest-migrate:
	python3 scripts/github-repository-bootstrap/manifest_state.py migrate --write
