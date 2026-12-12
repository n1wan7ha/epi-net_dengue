# 3. Collect every day in the cloud

Date: 12 December 2026. Status: accepted.

## Context

Daily updates can disappear from the source site, and a file that was never saved cannot be recovered. Collection should not depend on one laptop being switched on.

## Decision

- A GitHub Actions job runs twice a day and saves new documents to a private Supabase bucket. On Sundays it also downloads known files again to find silent replacements.
- The live manifest is kept in the bucket. The copy in Git is a snapshot, updated through normal pull requests.
- The job can only read the repository. It does not commit anything.
- A run fails if a document cannot be saved, or if the site lists nothing. GitHub then emails the owner.

## Consequences

- The manifest in Git can be a few days behind the one in the bucket.
- GitHub may delay scheduled runs, so `retrieved_at` can be later than the planned time. Use `uploaded_at` for availability.
- GitHub turns off scheduled jobs in a public repository after 60 days without activity. This matters once development slows down.
