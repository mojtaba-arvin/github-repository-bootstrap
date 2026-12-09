.PHONY: test manifest-validate manifest-migrate template-update template-adopt

test:
	python3 -m unittest discover -s tests -v

manifest-validate:
	python3 scripts/github-repository-bootstrap/manifest_state.py validate

manifest-migrate:
	python3 scripts/github-repository-bootstrap/manifest_state.py migrate --write

# Requires gh auth with Contents:write, Issues:write, and Pull requests:write on the destination.
# SOURCE_SHA must equal HEAD of this Bootstrap checkout; the updater verifies origin and ancestry.
template-update:
	@test -n "$(TARGET_REPOSITORY)" || (echo "Set TARGET_REPOSITORY=OWNER/REPOSITORY" >&2; exit 2)
	@test -n "$(SOURCE_SHA)" || (echo "Set SOURCE_SHA to a full immutable Bootstrap commit SHA" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/template_update.py --target-repository "$(TARGET_REPOSITORY)" --source-sha "$(SOURCE_SHA)"

# Read-only adoption preview for a repository that does not yet have a Bootstrap manifest.
# Apply/PR creation is intentionally not exposed until the adoption write path is implemented.
template-adopt:
	@test -n "$(TARGET_REPOSITORY)" || (echo "Set TARGET_REPOSITORY=OWNER/REPOSITORY" >&2; exit 2)
	@test -n "$(SOURCE_SHA)" || (echo "Set SOURCE_SHA to a full immutable Bootstrap commit SHA" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/adoption.py --target-repository "$(TARGET_REPOSITORY)" --source-sha "$(SOURCE_SHA)"
