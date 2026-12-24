# Business Suite | ChatGPT and Codex context

This guide covers nine repositories in the wider suite. Treat these repositories under [bartytime4life](https://github.com/bartytime4life) as one manufacturing workflow with separate data owners. For GitHub lookups use the exact repository names below. Check current source before recommending changes. Cite the repository and file for each finding. Distinguish implemented connections from proposed ones.

## Follow an order

Sales hands a confirmed order to Production Demand Desk. Desk plans the build and identifies material needs. Purchasing manages requests and purchase orders. Shipping & Receiving records dock activity. Ledger handles financial records. Operations compares published records for discrepancies. Workflow turns shared information into assigned tasks. Each app can run independently.

For a short shipment, compare the ordered quantity, dock quantity, usable quantity and invoice quantity separately. Trace the original IDs through partial deliveries, returns and reversals. Check that refreshing Workflow preserves manual assignments. Start with Workflow/scripts/network-smoke.mjs and Sales/scripts/suite-smoke.mjs for an executable example.

Maintenance uses Workflow to review published records and send tasks. A low-stock task for a buyer does not itself create a purchase order. Central Storage protects application data and supports installation and recovery. Verify coverage in its current configuration before promising that a particular app is backed up.

## Where to work

Run commands from the listed checkout unless a subfolder is specified. Use Node 24 and Python 3.11 or later. For Accounting, activate a Python environment with the dependencies in requirements.txt installed.

| GitHub repository | Responsibility and starting points | Local check |
| --- | --- | --- |
| [Sales](https://github.com/bartytime4life/Sales) | Quotes and orders. See docs/companions.md and lib/ | npm test |
| [production-demand-desk](https://github.com/bartytime4life/production-demand-desk) | Production planning, demand and returns. See contract.cjs and docs/connect-apps.md | npm test |
| [purchasing-manager](https://github.com/bartytime4life/purchasing-manager) | Requests, approvals, stock and purchase orders. See CONTRIBUTING.md and docs/architecture.md | npm run verify |
| [bartytime4life-Shipping---Receiving](https://github.com/bartytime4life/bartytime4life-Shipping---Receiving) | Dock arrivals, shipments and returns. See receiving.mjs, shipping.mjs and returns.mjs | npm test |
| [Accounting](https://github.com/bartytime4life/Accounting) | Ledger, bills, invoices and payments. See docs/connections.md and src/ | python -m unittest discover -s tests |
| [Operations](https://github.com/bartytime4life/Operations) | Reconciliation and discrepancy reports. See src/reader.mjs and src/report.mjs | npm test |
| [Workflow](https://github.com/bartytime4life/Workflow) | Tasks, assignments and integration. See docs/suite.md and lib/integration.mjs | npm run check |
| [Maintenance-](https://github.com/bartytime4life/Maintenance-) | Equipment, work orders and spares. See plant/README.md and plant/bridge.mjs | cd plant && node --test |
| [Business-Central-storage-Backup](https://github.com/bartytime4life/Business-Central-storage-Backup) | Installation, backup and recovery. See backup.py, live.py and test_connected.py | python -m unittest |

## Working across repositories

For a single checkout, run the relevant local check above. For integration tests, place the required repositories side by side under their GitHub names. Use synthetic data and set CENTRAL_BACKUP_ON_START=0 in the test shell.

- **Order flow** · With the first seven checkouts present and Ledger dependencies available, run `npm run test:suite` in Workflow. This checks the order lifecycle and task assignment. Set SALES_SMOKE_PYTHON to the Python executable with Ledger dependencies if necessary.
- **Maintenance** · Set WORKFLOW_SOURCE to the absolute path of a trusted Workflow checkout before running the plant tests to include task routing and retry checks.
- **Recovery** · Run Central Storage's tests separately. Passing the order flow alone does not verify recovery.

The integration tests need loopback connections. The order flow also creates temporary directory junctions on Windows. Report any tests that could not run.

## Using this guide in ChatGPT

With GitHub connected, ask ChatGPT to read [the suite guide in Workflow](https://github.com/bartytime4life/Workflow/blob/main/BUSINESS-SUITE.md) and inspect the relevant repositories. For example, “Trace a partial delivery from the dock to the buyer, Ledger and Workflow. Show the files involved, flag gaps and propose tests before changing code.”

Keep this guide consistent across the nine repositories when ownership or integration contracts change. If copies disagree, check the current implementation and flag the difference.
