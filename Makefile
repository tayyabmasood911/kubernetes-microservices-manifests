.PHONY: help render-dev render-staging render-prod validate test

PYTHON ?= python3

help:
	@echo "Available targets:"
	@echo "  make render-dev      - Render Kustomize manifests for dev"
	@echo "  make render-staging  - Render Kustomize manifests for staging"
	@echo "  make render-prod     - Render Kustomize manifests for production"
	@echo "  make validate        - Render all overlays and validate YAML"
	@echo "  make test            - Run pytest validation suite"

render-dev:
	kubectl kustomize overlays/dev

render-staging:
	kubectl kustomize overlays/staging

render-prod:
	kubectl kustomize overlays/production

validate:
	kubectl kustomize base > /dev/null
	kubectl kustomize overlays/dev > /dev/null
	kubectl kustomize overlays/staging > /dev/null
	kubectl kustomize overlays/production > /dev/null
	$(PYTHON) -c "import pathlib, yaml; [list(yaml.safe_load_all(p.read_text(encoding='utf-8'))) for p in pathlib.Path('.').rglob('*.yaml') if '.git' not in p.parts]"

test:
	$(PYTHON) -m pytest -v
