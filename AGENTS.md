# Business Suite development

Read [BUSINESS-SUITE.md](BUSINESS-SUITE.md) for the cross-repository map. Verify behavior in the current source and read the local README and contribution or development guide. If another repository is unavailable, identify what remains unverified.

1. Check git status and the current branch inside each affected checkout. Never stage the parent directory. Preserve local work. Use a separate topic branch per affected repo with the same short feature name.
2. Trace a change from the record owner to each reader. Identify any changes to fields, identifiers, file paths, units, retries, permissions, snapshots or restore behavior. Preserve compatibility during staggered upgrades. Keep standalone operation working.
3. Use synthetic fixtures and temporary data roots. Keep CENTRAL_BACKUP_ON_START=0 for test servers. Avoid live shares, connected accounts, installers, scheduled tasks, external notifications and production data. Some package install hooks provision backup software. Review those hooks before installing anything.
4. Run the affected tests in BUSINESS-SUITE.md. For cross-app changes follow the integration checks there when the required checkouts are available. Report failures, skips, and the scope actually tested. Update relevant guides and contract tests alongside behavior.
5. Review diffs separately. Summarize by repository with deployment order and any migration or rollback steps. Keep changes local unless asked to publish. Never put private data or credentials in these public repos.
