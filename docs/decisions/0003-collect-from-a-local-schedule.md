# 3. Collect on a local schedule, store and watch in the cloud

Date: 12 December 2026. Status: accepted.

## Context

Daily updates can disappear from the source site, and a file that was never saved cannot be recovered. We first tried to collect from GitHub Actions. On 12 December 2026 both attempts timed out while connecting to the NDCU site, while the same site answered normally from a computer in Sri Lanka. We do not know the reason. It may be a firewall rule.

## Decision

- A scheduled task on a computer in Sri Lanka collects twice a day. If the computer was off, the task runs when it is next on.
- Every file and the live manifest are copied to a private Supabase bucket, so the archive survives the loss of that computer.
- A GitHub Actions job checks once a day that the last successful collection is recent. If it is more than three days old, the job fails and GitHub emails the owner.
- We do not use proxies to get around the connection problem.
- The manifest in Git is a snapshot, updated through normal pull requests.

## Consequences

- If the computer is off for days, a document that is published and removed in that time is lost.
- `retrieved_at` depends on when the computer was on. Use `uploaded_at` for availability.
- GitHub turns off scheduled jobs in a public repository after 60 days without activity.
