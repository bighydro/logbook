# Board

Logbook is at 1.2.0, released 2026-11-21: the Day page, Keep and sign, and four of the Library's five doors are on `main`. The most important open item is PR #472, which makes held mail answer at its gate and makes a bad `owner.json` fail closed before anything leaves a signed day. This board does not cover running one's own record, and it cannot see work in local copies that has not been pushed.

## Now

- [ ] Review and merge the held-mail follow-ups, with signed commits · owner: carl · size: S · does: carl · from: PR #472
- [ ] Write RFC 0034 amendment 5 into RFC 0034: a later signature gives a disposition to an earlier day's open loose end · owner: agent · size: M · does: both · from: RFC 0043 slice C (§13.5)
- [ ] Decide where the day in a word is kept: a note labelled `word`, or the signature's `note` · owner: carl · size: S · does: carl · from: RFC 0043 §16 question 3
- [ ] Decide `--keep` beside `--kept`: keep the name, or fold kept sentences into `--accept` · owner: carl · size: S · does: carl · from: RFC 0043 §16 question 6
- [ ] Build Ask v2, off until the owner adds a `chat` entry, the first one local-only at tier 1 · owner: agent · size: XL · does: agent · from: RFC 0047 §13 and §15 question 7
- [ ] Run the stranger rehearsal of issue #334 again on 1.2.0, and list what is still open · owner: agent · size: M · does: agent · from: issue #334
- [ ] Move logbook-ts's `REFERENCE` from the 1.1.0 tag to 1.2.0 · owner: agent · size: S · does: agent · from: ROADMAP "0 · Harbour"

## Next

- [ ] Build RFC 0034 amendment 5 in `day sign` and `promises`, test first · owner: agent · size: L · does: agent · from: RFC 0043 slice C (§13.5)
- [ ] Decide the evening hour, and closing the day on request · owner: carl · size: S · does: carl · from: RFC 0043 §16 question 1
- [ ] Decide whether ADR 0005 becomes one message per time of day · owner: carl · size: S · does: carl · from: RFC 0043 §16 question 7
- [ ] Recognise files ahead of `logbook.json` after a crash in `verify` · owner: agent · size: M · does: agent · from: issue #45
- [ ] Decide, for each lab reader, whether it moves to the spec or is deleted; all ten have been in `logbook/labs/` more than a month · owner: carl · size: M · does: carl · from: PR #212
- [ ] Bring ROADMAP passage 0's list of what has landed past #212 · owner: agent · size: S · does: both · from: ROADMAP "0 · Harbour"
- [ ] Say in ROADMAP and README that the package's 1.x is not the format's v1.0 · owner: carl · size: S · does: carl · from: ROADMAP "3 · v1.0"
- [ ] Decide whether the profile freeze ends at v1.0 or has no end, and say it in ROADMAP · owner: carl · size: S · does: carl · from: RFC 0031 question 9
- [ ] Name slices F to J in RFC 0043 §15, as their pull requests name them · owner: agent · size: S · does: both · from: PR #361
- [ ] Make `show` and `resolve` agree with SPEC §3.2 on alias-walk labels, day order and run end · owner: agent · size: M · does: agent · from: issue #97
- [ ] Collapse one event from `ios-calendar` and `ics` into one row in `show` · owner: agent · size: M · does: agent · from: issue #93
- [ ] Decide `social/v1`: its comment period has passed · owner: carl · size: S · does: carl · from: RFC 0048

## Waiting

- [ ] Merge Hold's sender fates and held-back mail on the Day page · owner: carl · size: S · does: carl · from: PR #468 — waits for PR #472, and for its commits to be signed
- [ ] Close or fix the Day's "with…" field on a gated page · owner: agent · size: S · does: both · from: issue #368 — CHANGELOG 1.1.0 says the field gives only the names its tiers give; issue #368 is still open
- [ ] Mark RFC 0031 adopted · owner: carl · size: S · does: carl · from: RFC 0031 — its five steps merged (#220, #222, #223, #221, and logbook-ts `tests/profiles.test.ts`); its status line says draft
- [ ] Mark RFC 0034 adopted · owner: carl · size: S · does: carl · from: RFC 0034 — `day sign` and its amendments are built (#229, #232, #238, #324); its status line says draft

## Parked

- [ ] Build Holdings, the fifth door, at `/holdings` · owner: agent · size: XL · does: both · from: RFC 0047 §11
- [ ] Build local days behind the `local_days` setting · owner: agent · size: XL · does: agent · from: RFC 0044 §10
- [ ] Build the anchor: a signed day's hash in a public timestamp proof · owner: agent · size: XL · does: both · from: RFC 0039
- [ ] Wire a real model into the relationship reader · owner: agent · size: L · does: agent · from: PR #284
- [ ] Close the open questions of `story/v1` with its co-author · owner: carl · size: M · does: carl · from: RFC 0028
- [ ] Tell media never downloaded from media deleted in `whatsapp` · owner: agent · size: M · does: agent · from: issue #53
- [ ] Read the Takeout mail User Settings folder · owner: agent · size: M · does: agent · from: issue #235

## Done

- [x] Hold the gcal tests under a busy machine · owner: bighydro · size: S · does: agent · from: PR #470 · done: 2026-11-23
- [x] Add a third mail mode to the crossing, all except junk · owner: bighydro · size: L · does: agent · from: PR #465 · done: 2026-11-21
- [x] Point the Homebrew formula at 1.2.0 · owner: bighydro · size: S · does: carl · from: PR #471 · done: 2026-11-21
- [x] Release 1.2.0 · owner: bighydro · size: S · does: carl · from: PR #469 · done: 2026-11-21
- [x] Make what a stranger reads true for 1.2 · owner: bighydro · size: M · does: agent · from: PR #466 · done: 2026-11-21
- [x] Give each person's birthday in `export notion`, under the gate · owner: bighydro · size: M · does: agent · from: PR #462 · done: 2026-11-20
- [x] Keep a year or number from matching inside a random id in tests · owner: bighydro · size: S · does: agent · from: PR #467 · done: 2026-11-20
- [x] Close a refused request gracefully, so a Windows client reads the refusal · owner: bighydro · size: S · does: agent · from: PR #464 · done: 2026-11-20
- [x] Count skipped `imessage` attachments per category · owner: bighydro · size: M · does: agent · from: PR #456 · done: 2026-11-20
- [x] Keep the sign form's count check from matching inside a random token · owner: bighydro · size: S · does: agent · from: PR #463 · done: 2026-11-20
