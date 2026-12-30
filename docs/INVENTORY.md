# WORKSPACE INVENTORY: projects
Scope: finance | Listed Files: 78 (525.4K)

## finance (5 files, 13.3K)
- .gitignore | 843B 54L
- LICENSE | 10.5K 190L
- Makefile | 1.2K 28L
- project.json | 221B 12L | json:dict(schema_version,name,version,+3)
- README.md | 541B 21L

## finance/bin (2 files, 20.9K)
- finance_cli.py | 18.1K 474L | cli; fn:buildParser,main
- serve_finance.py | 2.8K 100L | cli; fn:buildParser,main

## finance/data (1 files, 194B)
- .gitignore | 194B 7L

## finance/data/demo (3 files, 558B)
- demo_cad_checking.csv | 269B 7L
- demo_cad_visa.csv | 96B 3L
- demo_usd_card.csv | 193B 5L

## finance/data/ledger (1 files, 18.6K)
- journal.jsonl | 18.6K 22L

## finance/data/portal/advisor (5 files, 13.5K)
- accountant_pack.html | 5.2K 2L
- accountant_pack.md | 2.7K 68L
- cra_t2125.csv | 1021B 9L
- irs_schedule_c.csv | 684B 6L
- tax_rollup.json | 4.0K 159L | json:dict(year,reconciled,pnl_cad,+3)

## finance/data/portal/catalog (1 files, 3.8K)
- artifacts.json | 3.8K 128L | json:dict(schema_version,bundle_version,published_at,+3)

## finance/data/portal/family (2 files, 2.9K)
- trial_balance.json | 2.3K 89L | json:dict(entry_count,balanced,currencies)
- trial_balance_cad.csv | 664B 12L

## finance/data/portal/public (1 files, 17.4K)
- demo_bundle.json | 17.4K 752L | json:dict(demo_rollup,monte_carlo_default)

## finance/data/reports (14 files, 31.8K)
- accountant_pack_2026.html | 5.2K 2L
- accountant_pack_2026.md | 2.7K 68L
- cra_t2125_2026.csv | 1.0K 9L
- cra_t2125_2026.json | 1.5K 65L | json:dict(jurisdiction,forms,currency,+7)
- irs_schedule_c_2026.csv | 704B 6L
- irs_schedule_c_2026.json | 956B 42L | json:dict(jurisdiction,forms,currency,+6)
- monte_carlo_50y.json | 12.2K 601L | json:dict(params,seed,paths,+13)
- pnl_cad_2026.csv | 850B 15L
- pnl_cad_2026.json | 638B 26L | json:dict(currency,entity,year,+12)
- pnl_usd_2026.csv | 662B 12L
- pnl_usd_2026.json | 533B 22L | json:dict(currency,entity,year,+12)
- tax_rollup_2026.json | 4.0K 159L | json:dict(year,reconciled,pnl_cad,+3)
- trial_balance_cad_2026.csv | 664B 12L
- trial_balance_usd_2026.csv | 372B 7L

## finance/data/reports/staged_sources (11 files, 35.5K)
- accountant_pack.html | 5.2K 2L
- accountant_pack.md | 2.7K 68L
- advisor_tax_rollup.json | 4.0K 159L | json:dict(year,reconciled,pnl_cad,+3)
- cra_t2125.csv | 1021B 9L
- family_trial_balance.json | 2.3K 89L | json:dict(entry_count,balanced,currencies)
- irs_schedule_c.csv | 684B 6L
- pnl_cad.csv | 794B 15L
- pnl_usd.csv | 618B 12L
- public_demo.json | 17.4K 752L | json:dict(demo_rollup,monte_carlo_default)
- trial_balance_cad.csv | 664B 12L
- trial_balance_usd.csv | 372B 7L

## finance/docs (6 files, 56.5K)
- AGENTS.md | 3.1K 47L
- CHANGELOG.md | 1.7K 28L
- CLI.md | 3.3K 64L
- DECISIONS.md | 14.0K 253L
- DESIGN.md | 10.9K 193L
- INTERFACE.md | 23.6K 167L

## finance/lib/python/mxy/finance (12 files, 171.0K)
- __init__.py | 490B 19L
- CategoryEngine.py | 19.3K 469L | ✓test; cls:CategoryEngine(10m:normalizeMerchant,categorySpec,listCategories,addRule,loadOverrides,setTxOverride,setMerchantOverride,clearOverride,+2)
- LedgerStore.py | 21.2K 495L | ✓test; cls:LedgerStore(10m:validateEntry,loadEntries,knownTxIds,appendEntry,recordStatementTx,ingestTransactions,updateCategory,reconcileTransfers,+2)
- MetafinServer.py | 20.7K 510L | ✓test; cls:MetafinServer(8m:buildPolicy,buildActions,resolveHostPort,fromEnv,stageBundles,authenticate,dispatchRequest,createHttpServer)
- MonteCarloSim.py | 12.3K 322L | ✓test; cls:MonteCarloSim(5m:defaultParams,validateParams,percentileCents,runSim,compareScenarios)
- Paths.py | 6.3K 178L | ✓test; cls:Paths(12m:dataDir,localDir,docsDir,binDir,webDir,ledgerDir,reportsDir,portalDir,+4)
- PortalPublisher.py | 15.3K 417L | ✓test; cls:PortalPublisher(5m:demoEntries,buildSpecs,stageBundles,publishBundles,planCloudDeploy)
- ReportExporter.py | 18.0K 424L | ✓test; cls:ReportExporter(8m:formatDollars,compileTrial,renderTrialCsv,renderPnlCsv,renderTaxCsv,renderMarkdown,renderHtml,exportAll)
- ReportHtmlRenderer.py | 9.8K 248L | ✓test; cls:ReportHtmlRenderer(5m:formatDollars,renderPnlSection,renderTaxSection,renderTrialSection,renderDocument)
- StatementParser.py | 18.7K 457L | ✓test; cls:StatementParser(9m:computeSha256,parseAmountCents,parseDateIso,parseCsv,parseOfx,parsePdfText,parsePdfBytes,parseFile,+1)
- TaxRollupCompiler.py | 17.1K 419L | ✓test; cls:TaxRollupCompiler(6m:compilePnl,compileCraT2125,compileIrsSchedC,compileAll,writeReports,exportReports)
- TransferReconciler.py | 11.9K 295L | ✓test; cls:TransferReconciler(4m:extractBankLeg,isHumanLocked,matchTransfers,reconcileLedger)

## finance/tests/python/mxy/finance (11 files, 112.0K)
- TestCategoryEngine.py | 10.3K 275L | cli; cls:TestCategoryEngine(12m)
- TestLedgerStore.py | 14.8K 343L | cli; cls:TestLedgerStore(12m)
- TestMetafinServer.py | 18.3K 470L | cli; cls:_FastSim(1m),TestMetafinServer(12m)
- TestMonteCarloSim.py | 6.3K 160L | cli; cls:TestMonteCarloSim(10m)
- TestPaths.py | 8.9K 232L | cli; cls:TestPaths(17m)
- TestPortalPublisher.py | 9.0K 232L | cli; cls:_FastSim(1m),TestPortalPublisher(9m)
- TestReportExporter.py | 8.2K 201L | cli; cls:TestReportExporter(12m)
- TestReportHtmlRenderer.py | 7.7K 203L | cli; cls:TestReportHtmlRenderer(9m)
- TestStatementParser.py | 9.4K 239L | cli; cls:TestStatementParser(13m)
- TestTaxRollupCompiler.py | 7.9K 199L | cli; cls:TestTaxRollupCompiler(8m)
- TestTransferReconciler.py | 11.1K 271L | cli; cls:TestTransferReconciler(7m)

## finance/web (3 files, 27.4K)
- app.js | 15.2K 409L | cls:MetafinPortalApp(14m:formatCents,makeEl,buildHeaders,fetchJson,downloadExport,reconcileXfers,bindEvents,renderKpis,+6)
- index.html | 8.5K 189L
- styles.css | 3.8K 249L
