### Adapters
- `logbook add linkedin <zip|folder>` reads LinkedIn's data export: each message as `message/v1`, each
  connection as `social/v1` with the new action `connect` (RFC 0048, amended). A second run adds nothing,
  and a message Beeper already brought is left out and counted. Exports from before and after LinkedIn
  dropped connections' emails, companies and positions (20 December 2026) give the same lines. See
  docs/adapters/linkedin.md.
