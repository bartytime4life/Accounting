# Alignment spec

Version 0.2.1. Status: proposed. Modules implement it in stages; `data-root.md` is the first part in use.

This folder is the shared contract between four modules that work as one system:

| Module | Repository | Product name |
| --- | --- | --- |
| purchasing | `bartytime4life/purchasing-manager` | Purchasing Manager |
| ledger | `bartytime4life/Accounting` | Ledger |
| desk | `bartytime4life/production-demand-desk` | Production Demand Desk |
| shipping | `bartytime4life/bartytime4life-Shipping---Receiving` | Shipping & Receiving |

The same files, byte for byte, live at `docs/alignment/` in all four repositories.

## Files

| File | Holds |
| --- | --- |
| `glossary.md` | One meaning for each shared word |
| `ownership.json` | The one module that may write each record type, and who reads it |
| `ids.json` | ID prefixes and formats |
| `statuses.json` | Status values for each record type |
| `conventions.json` | Money, quantities, dates, time zones, weeks, names |
| `roles.json` | Shared roles and the control rules |
| `records.json` | Required fields of each record as it travels between modules |
| `outbox.md` | How records travel: file names, envelope, manifest |
| `data-root.md` | The one folder that holds a site's data, the setting that names it, and `site.json` |
| `site.example.json` | A filled-in `site.json` to copy |
| `data-root.cases.json` | Test cases every module runs against its own data root code |
| `reconciliation.json` | The checks that find disagreements between modules |
| `CHECKSUMS.json` | Version, a SHA-256 for each file above, and one for the whole set |

## Changing the spec

1. Edit the files in one repository.
2. Raise the version in this file, in each JSON file and in `CHECKSUMS.json`.
3. Recalculate `CHECKSUMS.json`. Checksums are taken with line endings as LF.
4. Copy the whole folder to the other three repositories in the same round of pull requests.

Each repository has a test that fails when a file no longer matches `CHECKSUMS.json`. A test in one repository cannot see the others. The copies are the same when the `set` value in `CHECKSUMS.json` is the same in all four.

## Rules that hold everywhere

- Every record type has exactly one writing module. Other modules read.
- A purchase is followed by its material requirement ID (`MR-`), carried on every later line.
- Modules exchange records only as outbox files. No module edits another module's files or database.
- An LLM may draft, classify, match and flag. It never approves and never does the arithmetic.
