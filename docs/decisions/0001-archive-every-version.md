# 1. Archive every version of every source file

Date: 12 December 2026. Status: accepted.

## Context

The National Dengue Control Unit site publishes several kinds of document: weekly bulletins, daily updates and a CSV of weekly cases by Medical Officer of Health area. Files are sometimes uploaded again with corrections.

A fair forecasting test must use only the numbers that were public at the time. If an old version is lost, that test can no longer be done.

## Decision

- Store each distinct file once, named by its SHA-256 hash.
- Keep an append-only manifest with the upload, modification and retrieval times.
- Keep the manifest in Git and the files outside it, because the documents belong to their publisher.

## Consequences

- Any result can be traced to an exact source file.
- `uploaded_at` is the earliest time we can prove for that file. An earlier version may have been removed before we started.
- Most bulletins for weeks 1-21 of 2026 were uploaded together on 3 June 2026 (UTC), so their upload times do not show the real publication delay.
