### Adapters
- `add claude-export` reads the rest of the Claude apps' export: every routine of Claude Code in the
  cloud is a `note/v1` line of your prompt (its name when the export withholds the prompt), every run of
  one an `event/v1` line linked to its routine, every file of artifact data a `document/v1` snapshot kept
  verbatim, and every artifact a `document/v1` line with its active version's files stored once by
  digest (older versions counted), the artifact's own content listed apart from the files its type
  provides. Each file is placed by its path in the export's `artifacts/<uuid>/versions/<id>/` layout; a
  path of no known shape is counted by its shape, never read.
