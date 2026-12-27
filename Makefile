PROJECT_DESC := Metafin ledger, CRA/IRS tax worksheets, and 50y Monte Carlo portal
include ../.Makefile.inherit

.PHONY: serve stage export demo reports reconcile publish-dry verify

serve: ## Serve Metafin Borg portal locally on http://127.0.0.1:7708
	@$(PYTHON) "$(PROJECT_DIR)/bin/serve_finance.py"

stage: ## Compile tax rollups and stage role-scoped Metafin portal bundles
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" stage

export: ## Export JSON, UTF-8 CSV, Markdown, and HTML5 accountant worksheets
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" reports

demo: ## Seed synthetic CAD/USD statements, reconcile, export CPA pack, and stage
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" demo

reports: ## Export JSON, UTF-8 CSV, Markdown, and HTML5 accountant worksheets
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" reports

reconcile: ## Match and reclassify cross-account bank and card internal transfers
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" reconcile

publish-dry: ## Stage RBAC portal catalog and validate dry-run publish plan
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" publish --dry-run

verify: ## Verify double-entry balance, zero-cent CRA/IRS proofs, and <150ms sim
	@$(PYTHON) "$(PROJECT_DIR)/bin/finance_cli.py" verify
