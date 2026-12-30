# RFC 0053 — payload profile `person-fact/v1`: one thing known of a person, and who said it

Status: draft · 2026-12-29 · comment period: two weeks

`resolution/v1` (RFC 0006) says who an identifier is and carries one `label`. Everything else an address book, a signature or the owner knows of a person has nowhere to go: a given name and a surname arrive joined into one text, and the birthday, the company and the role do not arrive. A birthday alone found a place, under `extra.birthday` of a resolution line, with no word on where it came from and nothing to say when two sources disagree.

This profile is one line for one field of one person, saying who said it. Several lines may stand for one field: that is a disagreement, and it is kept.

`person-fact/v1` is a new profile, not one of the RFC 0031 freezes: its schema may change while this RFC is a draft. `resolution/v1` is unchanged, and a person still binds only there.

## Line

`kind` MUST be `person-fact`. `tier` MUST be 2 or higher, and never below the lines that name the person. `source` is `manual` when `basis` is `owner`, and any other word otherwise. `at` is when the fact was written down; `end` is null.

## Payload

| Field | Type | Req | Meaning |
|---|---|---|---|
| `schema` | `"person-fact/v1"` | MUST | |
| `entity` | object | MUST | the person, `{ type: "person", id, registry: "logbook" }` as RFC 0006 mints them |
| `label` | string | SHOULD | the person's label at the time, for reading the log without any registry |
| `field` | string | MUST | `given`, `family`, `called`, `birthday`, `company`, `role`, `city` or `met` (how they met) |
| `value` | string | MUST | the value; a birthday is `YYYY-MM-DD`, or `--MM-DD` with no year |
| `verdict` | string | MUST | `is`, or `not`: the owner says this value is wrong. Only the owner says `not` |
| `basis` | string | MUST | who said it: `owner`, `person`, `contacts`, `profile` (a profile the person keeps on a network) or `calendar` |
| `evidence` | array of string | MAY | ids of the lines it was read from |
| `logbook_head` | hex sha256 | MAY | the head it was read against |
| `extra` | object | MAY | `batch`: the act that wrote it, one answer or one file, so the act can be undone whole |

As a JSON Schema:

```json
{"type":"object","required":["schema","entity","field","value","verdict","basis"],
 "properties":{"schema":{"const":"person-fact/v1"},
  "entity":{"type":"object","required":["type","id"],"properties":{"type":{"const":"person"},"id":{"type":"string"},"registry":{"type":"string"}}},
  "label":{"type":"string"},
  "field":{"enum":["given","family","called","birthday","company","role","city","met"]},
  "value":{"type":"string","minLength":1},
  "verdict":{"enum":["is","not"]},
  "basis":{"enum":["owner","person","contacts","profile","calendar"]},
  "evidence":{"type":"array","items":{"type":"string"}},
  "logbook_head":{"type":"string"},"extra":{"type":"object"}}}
```

## Rules

1. **The order of the bases decides.** For one field of one person a reader takes the standing line with the first basis of `owner`, `person`, `contacts`, `profile`, `calendar`, and within one basis the last in chain order. For `company`, `role` and `city`, which change in a life, `profile` goes before `contacts`. It MUST be able to show the others that say something else.
2. **The owner's word is never overruled**, by a later line of any other basis or by an import repeated.
3. **`not` takes a value out of the running**, whoever said it and whenever, until the owner says `is` of that value. A value is the same with case and spacing aside; a birthday with no year is the same as that day in any year.
4. **1 January is empty.** A birthday on 1 January whose basis is not `owner` MUST be read as not known: services write it for no date.
5. **A hint is not a fact.** A chat's display name, the domain of an address, a country code, or the day the owner wished somebody well MUST NOT be written as this profile. A reader MAY make a question of it.
6. **Retraction** (RFC 0003) applies; nothing is ever deleted.
7. **It stays home.** An export MUST leave these lines out unless its kinds name `person-fact`; a page that has no kinds to name (`export share day`, RFC 0025) MUST leave them out always, and a model that is told a day MUST NOT be told them. They are about somebody who was never asked, and a file read in one go puts hundreds of them on one day.
8. Nothing requires the line. A record with none is complete.

## Readers

`logbook people facts` and `logbook people questions` (`logbook.contrib.facts`). The crossing (`logbook.core.crossing`) leaves the kind home by rule 7, and so do the shared day (`logbook.core.share`), the dream's material (`logbook.contrib.dream`) and the exported pages; a day package names the line and never its payload. `serve mcp`, the owner's own door for an agent on the same machine, answers with it within its ceiling, as it does with every line. The Library shows it on a person's page, never on an exported site, and asks the day's questions at `/people/questions` (`logbook.contrib.questions_page`); a birthday a fact decides goes before one a resolution line carries (`extra.birthday`), wherever the Library shows a birthday.

## Example (synthetic)

The address book says Kari Nordmann of Oslo was born on 1 January; she says otherwise, and the owner answers:

```json
{"at":"2026-07-02T19:02:00Z","end":null,"tz":"Europe/Oslo","source":"manual","kind":"person-fact","tier":2,
 "payload":{"schema":"person-fact/v1",
 "entity":{"type":"person","id":"019cadd3-6bc0-7dcd-9133-000000000101","registry":"logbook"},
 "label":"Kari Nordmann","field":"birthday","value":"--03-12","verdict":"is","basis":"owner",
 "logbook_head":"8f1c…","extra":{"batch":"answer-019cadd3-6bc0-7dcd-9133-0000000001f1"}}}
```

## Notes

- **Why not more fields on `resolution/v1`.** It is frozen, and its lines hang on an identifier: a birthday written there belongs to a phone number, and is lost from sight when the number moves. It also has room for one value and none for a disagreement.
- **Why not `entity/v1`.** RFC 0037 keeps a person's `entity/v1` line to a label and aliases, with no basis.
- **Backwards compatibility.** No standing line changes meaning. A reader that does not know the profile skips the line.

## Open questions

1. Whether a person page should show what a source other than the winning one says, always or only on request.
2. Whether `extra.birthday` should be written as a fact from now on by `people review --from-google`, and read from both forever.
3. Whether phone numbers and addresses need a "no longer in use", which this profile does not say.
