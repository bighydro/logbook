### Adapters
- `add claude-export` reads the Claude apps' export as it comes now, one zip per part
  (`conversations-000.zip`, `projects-000.zip`, …, a big part going on in `-001`): the folder they are
  downloaded to, any one of them alone, and the older single zip, its folder and `conversations.json` as
  before. Every project is a `note/v1` line in your words (its description, your instructions, its
  documents stored once by digest; the starter project skipped), every memory file and Claude's memory of
  your conversations a `document/v1` line marked as machine text, every reflection one too, and every
  sign-in an `event/v1` line that makes no stay. A conversation names its project from
  `projects/<uuid>.json`. A changed project, memory or reflection supersedes its line; the same export
  added again writes nothing. A run says per part what it found, what is new, grown, unchanged and older,
  what it skipped and why, and names the parts it does not read yet (artifacts, their data, routines)
  and any it does not know. Sign-ins are read from `login_history.json` by its name; the account's
  profile (`users.json`) is never opened, and any other file beside them is counted and named.

### Profiles and spec
- RFC 0050 (draft): `document/v1`, a document a service keeps for or about the owner, stored by digest,
  with the machine mark when an agent wrote it.
