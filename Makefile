.PHONY: test release-metadata-validate manifest-validate manifest-migrate template-update template-adopt template-migrate

test:
	python3 -m unittest discover -s tests -v

# Validate the intended GitHub Release JSON payload before GH-008 publication.
release-metadata-validate:
	@test -n "$(RELEASE_JSON)" || (echo "Set RELEASE_JSON to the intended GitHub Release JSON payload" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/release_metadata.py --input "$(RELEASE_JSON)"

manifest-validate:
	python3 scripts/github-repository-bootstrap/manifest_state.py validate

manifest-migrate:
	python3 scripts/github-repository-bootstrap/manifest_state.py migrate --write

# Requires gh auth with Contents:write, Workflows:write, Issues:write, and Pull requests:write on the destination.
# SOURCE_SHA must equal HEAD of this Bootstrap checkout; the updater verifies origin and ancestry.
template-update:
	@test -n "$(TARGET_REPOSITORY)" || (echo "Set TARGET_REPOSITORY=OWNER/REPOSITORY" >&2; exit 2)
	@test -n "$(SOURCE_SHA)" || (echo "Set SOURCE_SHA to a full immutable Bootstrap commit SHA" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/template_update.py --target-repository "$(TARGET_REPOSITORY)" --source-sha "$(SOURCE_SHA)" --client cli

# Preview is read-only. APPLY=true creates an issue-linked destination PR.
# Apply requires destination Contents:write, Workflows:write, Issues:write, and Pull requests:write.
PROFILE ?= standard-agent
APPLY ?= false
template-adopt:
	@test -n "$(TARGET_REPOSITORY)" || (echo "Set TARGET_REPOSITORY=OWNER/REPOSITORY" >&2; exit 2)
	@test -n "$(SOURCE_SHA)" || (echo "Set SOURCE_SHA to a full immutable Bootstrap commit SHA" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/adoption.py --target-repository "$(TARGET_REPOSITORY)" --source-sha "$(SOURCE_SHA)" --profile "$(PROFILE)" --client cli $(if $(filter true,$(APPLY)),--apply,)

# Explicit remote PR migration for an existing consumer manifest v1.
template-migrate:
	@test -n "$(TARGET_REPOSITORY)" || (echo "Set TARGET_REPOSITORY=OWNER/REPOSITORY" >&2; exit 2)
	@test -n "$(SOURCE_SHA)" || (echo "Set SOURCE_SHA to a full immutable Bootstrap commit SHA" >&2; exit 2)
	python3 scripts/github-repository-bootstrap/adoption.py --migrate --target-repository "$(TARGET_REPOSITORY)" --source-sha "$(SOURCE_SHA)" --client cli $(if $(filter true,$(APPLY)),--apply,)
