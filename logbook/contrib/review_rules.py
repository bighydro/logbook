"""The rules `people review --auto` decides by: `policy/review.json`, rule classes the owner switches on.

`people review` proposes each observed person not yet placed against the canonical people it could
be, and until now every proposal waited for the owner. Most of them are plain: the same name spelled
the same way, or a newsletter's sender read as a person. The owner writes down which plain cases are
a yes and which a no, once, in `policy/review.json`, and `people review --auto` accepts and rejects by
them, writing exactly the lines `--accept` and `--reject` write. Everything no rule decides stays in
the queue for the owner ([ADR 0027](../../docs/adr/0027-people-review-by-rules.md)).

**The file.**

```json
{
  "yes": ["same-name", "surname-first", "middle-name", "email-spells-name"],
  "no": ["owner", "service-sender", "name-for-many", "role-mailbox", "address-for-several"],
  "many": 3,
  "service": ["noreply", "no-reply", "notifications", "mailer-daemon"],
  "role": ["accounting", "sales", "office", "info"],
  "service_domains": []
}
```

`yes` and `no` name the classes switched on, from `YES` and `NO`; a class not listed is off. `many`
is how many canonical people make a name "the same for many" (3 at least by default). `service` and
`role` are the words of an address's local part, `service_domains` whole domains whose every sender is
a service. A file that is not this shape raises `PolicyError` naming it, and nothing is decided. A
record without the file reads `DEFAULT`; `write_default` writes it, the first time `--auto` writes.

**The order.** The no's are tried first, in `NO`'s order, then the yes's, in `YES`'s: one no is enough
to reject, whatever a yes says. An observed person a yes would place with two people or more (two
canonical people of one name, which `people merge --pair` makes one) is left for the owner: rule
`ambiguous`. So is a yes that a name shown contradicts (`contradicts`: `Stian Lunde` writing from
`slunde@`, which spells Sara Lunde): rule `other-name`. A proposal from a Google contact (a new person)
is always left: rule `contact`. A pair the owner took back is always left: rule `detached`. Anything
else no rule speaks for is left: rule `none`.

**The classes.** No:

- `owner`: an identifier or a shown name of the observed person is the owner's: `policy/owner.json`'s
  names, emails, phones and handles and `owner_emails`, an address case aside and without its `+tag`,
  a number as E.164 (a
  WhatsApp JID read as the number), a handle with or without its service, a name by its words.
- `service-sender`: an address whose local part is a service's (`noreply`, `notify`, `invite`, `jira`,
  `reply+…`, …), whose domain is in `service_domains`, or has a relay's name as one of its parts
  (`SERVICE_DOMAIN_WORDS`: `hubspot`, `substack`, `e-junkie`, …).
- `name-for-many`: an observed person shown with the names of `many` canonical people or more: one
  address many names were shown under (a network's sender writing "X via Network" for each). Names are
  counted, not entries: one person in the record three times is `ambiguous`.
- `role-mailbox`: an address whose local part is a role (`accounting`, `sales`, `office`, `info`, …),
  shared by whoever holds it.
- `address-for-several`: an observed person shown with the names of two canonical people or more whose
  names are not one name. Someone the address could spell and no name shown names does not count: a
  relative with the same initial and surname makes no address a shared one.

Yes, comparing the shown names of the observed person with the canonical label, case, accents and
umlaut spelling aside (`ö` is `oe` and `o`, `ü` is `ue` and `u`, `ä` is `ae` and `a`, `ß` is `ss`, `ø`
is `oe` and `o`, `æ` is `ae`, `å` is `aa` and `a`):

- `same-name`: the same words in the same order.
- `surname-first`: `Surname, First` (a comma after the surname) is `First Surname`.
- `middle-name`: the same first and last word, a middle name or an initial on one side only, or an
  initial for the other's middle name.
- `email-spells-name`: an address's local part (before any `+tag`) is the first name or its initial
  and the surname: `kari.nordmann`, `knordmann`, `k_nordmann`, `karinordmann`.
- `work-address`: an address at a domain where the person has another address, spelling their first
  name, or first name and surname (`kari@` beside `kari.nordmann@`), never at a public mail domain.

**Not people** (`not_a_person`): while `service-sender` is on, a service sender is an organisation and is
never proposed; a group chat (`…@g.us`) is a group and a bot (a handle ending in `bot`, a name whose last
word is `Bot`, a sender of `policy/agents.json`) an agent, always. A reading: nothing is written. A pair
whose line the owner retracted, a yes or a no (`people detach`, `people review --undo-auto`), is never
decided by a rule again (`detached`).

`decide` is pure: the queue, the rules and the owner in, one `Verdict` per proposal out."""

from __future__ import annotations

import functools
import json
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

from ..core import present
from ..core.policy import PolicyError
from ..core.resolve import Ref
from . import people_merge

if TYPE_CHECKING:
    from .people_review import Observed, Proposal

REVIEW_FILE = PurePosixPath("policy/review.json")
YES_DECISION, NO_DECISION, OWNER_DECISION = "yes", "no", "for you"
DECISIONS = (YES_DECISION, NO_DECISION, OWNER_DECISION)
NO = ("owner", "service-sender", "name-for-many", "role-mailbox", "address-for-several")
YES = ("same-name", "surname-first", "middle-name", "email-spells-name", "work-address")
AMBIGUOUS, CONTACT, NONE, DETACHED = "ambiguous", "contact", "none", "detached"  # why a proposal stays
OTHER_NAME = "other-name"  # a rule says yes and a name shown says somebody else
PROFILE = "profile"  # only a name speaks for joining a network's profile to somebody
LEFT = (AMBIGUOUS, OTHER_NAME, PROFILE, CONTACT, NONE, DETACHED)
BY_NAME = ("same-name", "surname-first", "middle-name")  # the yeses a name alone gives
NETWORKS = ("instagram", "linkedin", "telegram", "twitter")  # anybody may open a profile under any name there
HANDLE_SERVICES = ("github", *NETWORKS)  # `<service>:<login>` handles
# the id a chat bridge gives an account on a network: `@instagramgo_17000000001:beeper.local`
BRIDGED = re.compile(
    r"^@(?:instagramgo|facebookgo|linkedin|telegram|twitter)_[^:\s]+:[\w.-]+$", re.IGNORECASE
)
ORGANISATION, GROUP, AGENT = "organisation", "group", "agent"  # what an observed entry is when no person
NOT_PEOPLE = (ORGANISATION, GROUP, AGENT)
SERVICE = (
    "noreply", "no-reply", "donotreply", "do-not-reply", "notification", "notifications", "notify",
    "mailer-daemon", "postmaster", "bounce", "bounces", "alert", "alerts", "newsletter", "newsletters",
    "news", "updates", "digest", "automated", "system", "robot", "invitations", "calendar-notification",
    "messages-noreply", "info-noreply", "invite", "invites", "invitation", "jira", "reply", "replies",
)  # fmt: skip
# whole domains every sender of which is a service: a relay or a notifier writing in a person's name
SERVICE_DOMAINS = (
    "hubspot.com", "hubspotemail.net", "substack.com", "e-junkie.com", "greenvelope.com", "evite.com",
    "paperlesspost.com", "punchbowl.com", "eventbrite.com", "atlassian.net", "mailchimp.com", "mcsv.net",
    "sendgrid.net", "amazonses.com",
)  # fmt: skip
# words of a domain that make every sender at it a service, whatever comes before or after them
SERVICE_DOMAIN_WORDS = ("hubspot", "substack", "e-junkie", "greenvelope", "mailchimp")
ROLE = (
    "accounting", "accounts", "billing", "invoice", "invoices", "finance", "sales", "office", "info",
    "contact", "hello", "admin", "team", "support", "help", "helpdesk", "service", "hr", "jobs", "careers",
    "booking", "bookings", "reservations", "reception", "orders", "press", "marketing", "mail", "post",
    "kontakt", "buchhaltung", "verkauf", "buero", "rechnung", "regnskap", "salg", "kontor", "faktura",
)  # fmt: skip
MANY = 3
DEFAULT: dict[str, Any] = {
    "yes": list(YES),
    "no": list(NO),
    "many": MANY,
    "service": list(SERVICE),
    "role": list(ROLE),
    "service_domains": list(SERVICE_DOMAINS),
}
# the umlaut spellings: each letter's ways of being written in ASCII, the first the transliteration
SPELLINGS = {
    "ö": ("oe", "o"), "ü": ("ue", "u"), "ä": ("ae", "a"), "ß": ("ss",), "ø": ("oe", "o"), "æ": ("ae",),
    "å": ("aa", "a"), "œ": ("oe",), "ð": ("d",), "đ": ("d",), "ł": ("l",), "þ": ("th",),
}  # fmt: skip
SEPARATORS = re.compile(r"[._+\-]+")


@dataclass(frozen=True)
class Rules:
    """`policy/review.json` read: the classes switched on and the words they use."""

    yes: tuple[str, ...] = YES
    no: tuple[str, ...] = NO
    many: int = MANY
    service: frozenset[str] = frozenset(w.replace("-", "") for w in SERVICE)
    role: frozenset[str] = frozenset(ROLE)
    service_domains: frozenset[str] = frozenset(SERVICE_DOMAINS)

    def to_json(self) -> dict[str, Any]:
        return {"yes": list(self.yes), "no": list(self.no), "many": self.many}


def path_of(root: Path) -> Path:
    return Path(root).joinpath(*REVIEW_FILE.parts)


def read(root: Path) -> Rules:
    """The rules of the record at `root`: its `policy/review.json`, `DEFAULT` when there is none.
    `PolicyError` names a file that is not the documented shape, and what is wrong with it."""
    path = path_of(root)
    if not path.exists():
        return parse(DEFAULT, path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as e:
        raise PolicyError(f"{REVIEW_FILE.as_posix()} cannot be read: {type(e).__name__}") from None
    except ValueError as e:
        raise PolicyError(f"{REVIEW_FILE.as_posix()} is not JSON: {e}") from e
    return parse(data, path)


def parse(data: object, path: Path) -> Rules:
    name = REVIEW_FILE.as_posix()
    if not isinstance(data, dict):
        raise PolicyError(f"{name} must be an object with `yes` and `no`, each a list of rule classes")
    unknown = sorted(set(data) - set(DEFAULT))
    if unknown:
        raise PolicyError(f"{name}: unknown key {', '.join(unknown)}; the keys are {', '.join(DEFAULT)}")

    def words(key: str) -> list[str]:
        values = data.get(key, DEFAULT[key])
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            raise PolicyError(f"{name}: `{key}` must be a list of strings")
        return [v.strip().casefold() for v in values if v.strip()]

    yes, no = words("yes"), words("no")
    for key, chosen, known in (("yes", yes, YES), ("no", no, NO)):
        wrong = [c for c in chosen if c not in known]
        if wrong:
            raise PolicyError(
                f"{name}: `{key}` has no class {', '.join(wrong)}; its classes are {', '.join(known)}"
            )
    many = data.get("many", MANY)
    if not isinstance(many, int) or isinstance(many, bool) or many < 2:
        raise PolicyError(f"{name}: `many` must be a whole number, 2 or more")
    return Rules(
        tuple(c for c in YES if c in yes),
        tuple(c for c in NO if c in no),
        many,
        frozenset(w.replace("-", "").replace("_", "").replace(".", "") for w in words("service")),
        frozenset(words("role")),
        frozenset(words("service_domains")),
    )


def write_default(root: Path) -> Path | None:
    """`policy/review.json` with `DEFAULT`, when the record has none; the path written, else None."""
    path = path_of(root)
    if path.exists():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(DEFAULT, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return path


# -- names ---------------------------------------------------------------------------------------------------


@functools.lru_cache(maxsize=16384)  # the review holds a few thousand names against each other
def spellings(label: str) -> tuple[tuple[str, ...], ...]:
    """The words of a name, case, accents and punctuation aside, in every umlaut spelling: `Jørgen
    Müller` is (`joergen`, `mueller`), (`jorgen`, `muller`) and the two mixed. A comma is a word of its
    own (`,`), so `surname-first` can tell `Berg, Liv` from `Berg Liv`."""
    text = label.casefold()
    words = re.sub(r",", " , ", text).split()
    options: list[list[str]] = []
    for word in words:
        options.append(_word_spellings(word))
    found: list[tuple[str, ...]] = [()]
    for opts in options:
        found = [(*prefix, o) for prefix in found for o in opts if o][:64]
    return tuple(w for w in dict.fromkeys(found) if w)


def _word_spellings(word: str) -> list[str]:
    if word == ",":
        return [","]
    variants = [""]
    for ch in word:
        ways = SPELLINGS.get(ch)
        if ways is None:
            plain = unicodedata.normalize("NFKD", ch)
            plain = "".join(c for c in plain if not unicodedata.combining(c))
            ways = (re.sub(r"[^\w]|_", "", plain),)
        variants = [v + w for v in variants for w in ways][:8]
    return list(dict.fromkeys(variants))


def _plain(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(w for w in words if w != ",")


def same_name(shown: str, label: str) -> bool:
    """The same words in the same order, in some spelling of each; two words at least."""
    for a in spellings(shown):
        if "," in a:
            continue
        for b in spellings(label):
            b = _plain(b)
            if len(a) >= 2 and a == b:
                return True
    return False


def surname_first(shown: str, label: str) -> bool:
    """`Surname, First [Middle]` is `First [Middle] Surname`, in some spelling; either side may be
    the one with the comma."""
    for x, y in ((shown, label), (label, shown)):
        for a in spellings(x):
            if a.count(",") != 1 or a.index(",") == 0 or a.index(",") == len(a) - 1:
                continue
            cut = a.index(",")
            turned = (*a[cut + 1 :], *a[:cut])
            for b in spellings(y):
                if "," not in b and len(turned) >= 2 and turned == b:
                    return True
    return False


def middle_name(shown: str, label: str) -> bool:
    """The same first and last word (a `Surname, First` turned first), and between them a middle
    name or an initial on one side only, or an initial on one side for the other's middle name."""
    for a in _ordered(shown):
        for b in _ordered(label):
            if len(a) < 2 or len(b) < 2 or a == b or a[0] != b[0] or a[-1] != b[-1]:
                continue
            middle_a, middle_b = a[1:-1], b[1:-1]
            if not middle_a or not middle_b:
                return True
            if len(middle_a) == len(middle_b) and all(
                x == y or (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y))
                for x, y in zip(middle_a, middle_b, strict=True)
            ):
                return True
    return False


def _ordered(label: str) -> list[tuple[str, ...]]:
    """Each spelling of a name in first-name order: `Surname, First` turned."""
    found = []
    for a in spellings(label):
        if a.count(",") == 1 and 0 < a.index(",") < len(a) - 1:
            cut = a.index(",")
            found.append((*a[cut + 1 :], *a[:cut]))
        elif "," not in a:
            found.append(a)
    return found


def email_spells(address: str, label: str) -> bool:
    """An address's local part (before any `+tag`) is the label's first name or its initial and its
    surname, joined or between `.`, `_` or `-`, in some spelling."""
    local = address.strip().casefold().split("@", 1)[0].split("+", 1)[0]
    if not local:
        return False
    tokens = tuple(t for t in SEPARATORS.split(local) if t)
    joined = "".join(tokens)
    for words in _ordered(label):
        if len(words) < 2:
            continue
        first, last = words[0], words[-1]
        if len(first) < 2:
            continue
        for given in (first, first[0]):
            if tokens == (given, last) or joined == given + last:
                return True
    return False


def one_name(a: str, b: str) -> bool:
    """Whether two names are one, by any reading the rules or the queue's evidence have."""
    return same_name(a, b) or surname_first(a, b) or middle_name(a, b) or people_merge.similar_names(a, b)


def shown_as(o: Observed, label: str) -> bool:
    """Whether a name the observed person was shown with is `label`."""
    return any(one_name(shown, label) for shown in o.labels)


def contradicts(o: Observed, label: str) -> bool:
    """Whether a name the observed person was shown with is somebody else's than `label`: two people of
    one initial and surname, or one address two people write from. An address or a number shown as a
    name says nothing, nor does a single word that is one of the label's or the address's own local part."""
    locals_ = {"".join(found[2]) for a in addresses(o) if (found := _local_tokens(a)) is not None}
    for shown in o.labels:
        if "@" in shown or not any(c.isalpha() for c in shown) or one_name(shown, label):
            continue
        words = [_plain(w) for w in spellings(shown)]
        theirs = {word for w in spellings(label) for word in w}
        if any(len(w) == 1 and w[0] in theirs for w in words):
            continue
        if any("".join(SEPARATORS.split("".join(w))) in locals_ for w in words if len(w) == 1):
            continue
        return True
    return False


# -- addresses -----------------------------------------------------------------------------------------------


def _local_tokens(address: str) -> tuple[str, str, tuple[str, ...]] | None:
    """(local part, domain, the local part's words) of an address; None for no address."""
    if not people_merge.ADDRESS.match(address.strip()):
        return None
    local, domain = address.strip().casefold().rsplit("@", 1)
    local = local.split("+", 1)[0]
    return local, domain, tuple(t for t in SEPARATORS.split(local) if t)


def is_service(address: str, rules: Rules) -> bool:
    found = _local_tokens(address)
    if found is None:
        return False
    local, domain, tokens = found
    if domain in rules.service_domains or any(domain.endswith("." + d) for d in rules.service_domains):
        return True
    if any(word in domain.split(".") for word in SERVICE_DOMAIN_WORDS):
        return True
    joined = "".join(tokens)
    pieces = set(tokens) | {joined}
    pieces |= {"".join(tokens[i : i + 2]) for i in range(len(tokens) - 1)}
    pieces |= {"".join(tokens[i : i + 3]) for i in range(len(tokens) - 2)}
    return bool(pieces & rules.service) or local.replace("-", "") in rules.service


def is_role(address: str, rules: Rules) -> bool:
    found = _local_tokens(address)
    if found is None:
        return False
    local, _domain, tokens = found
    return local in rules.role or (bool(tokens) and tokens[0] in rules.role)


def addresses(o: Observed) -> list[str]:
    """The addresses an observed person was seen by: an `email` ref, or a `handle` that is one."""
    return [
        v for (k, v) in o.identifiers if k in ("email", "handle") and people_merge.ADDRESS.match(v.strip())
    ]


FREE_MAIL = frozenset(
    {
        "gmail.com", "googlemail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "msn.com",
        "icloud.com", "me.com", "mac.com", "aol.com", "gmx.de", "gmx.net", "gmx.ch", "web.de", "proton.me",
        "protonmail.com", "online.no", "bluewin.ch", "t-online.de", "yandex.com", "mail.com",
    }
)  # fmt: skip  # public mail: a domain two people share there says nothing about them


def spells_first(address: str, label: str) -> bool:
    """An address's local part (before any `+tag`) is the label's first name alone, in some spelling."""
    found = _local_tokens(address)
    return found is not None and any(len(words) >= 2 and found[0] == words[0] for words in _ordered(label))


def work_address(address: str, refs: Iterable[Ref], label: str) -> str | None:
    """The person's other address at the domain of `address`, when `address` spells their first name (or
    first name and surname) there; None otherwise, and always at a public mail domain (`FREE_MAIL`)."""
    found = _local_tokens(address)
    if found is None or found[1] in FREE_MAIL:
        return None
    if not (spells_first(address, label) or email_spells(address, label)):
        return None
    for kind, value in refs:
        theirs = _local_tokens(value) if kind in ("email", "handle") else None
        if (
            theirs is not None
            and theirs[1] == found[1]
            and value.strip().casefold() != address.strip().casefold()
        ):
            return value
    return None


def meeting_keys(label: str, refs: Iterable[Ref]) -> set[tuple[str, str]]:
    """The keys a canonical person is met by an address on (`people_review._Meeting`): the compact
    spellings of their first name or its initial and surname (`livberg`, `lberg`), and their first name
    at each domain they have an address at, never a public one (`liv@firma.example.org`)."""
    keys: set[tuple[str, str]] = set()
    names = [w for w in _ordered(label) if len(w) >= 2 and len(w[0]) >= 2]
    for words in names:
        keys |= {("spelled", f"{given}{words[-1]}") for given in (words[0], words[0][0])}
    for kind, value in refs:
        found = _local_tokens(value) if kind in ("email", "handle") else None
        if found is not None and found[1] not in FREE_MAIL:
            keys |= {("first@", f"{words[0]}@{found[1]}") for words in names}
    return keys


def address_keys(address: str) -> set[tuple[str, str]]:
    """The keys an observed address meets canonical people on: its local part's words (as a name's),
    the local part without separators (`liv.berg` is `livberg`), and itself as a first name at its
    domain."""
    found = _local_tokens(address)
    if found is None:
        return set()
    local, domain, tokens = found
    keys = {("word", t) for t in tokens if len(t) > 1}
    keys.add(("spelled", "".join(tokens)))
    if domain not in FREE_MAIL:
        keys.add(("first@", f"{local}@{domain}"))
    return keys


GROUP_CHAT = re.compile(r"@g\.us$")


def not_a_person(o: Observed, rules: Rules, agents: Iterable[str] = ()) -> str | None:
    """`organisation`, `group` or `agent` when the observed entry is no person: a service sender (by
    `is_service`) or a newsletter is an organisation, a group chat (a WhatsApp group id, `…@g.us`) a
    group, a bot (a handle ending in `bot`, a name whose last word is `Bot`, a sender `policy/agents.json`
    names) an agent. None for anyone else."""
    refs = [o.key, *o.identifiers]
    if any(GROUP_CHAT.search(value.strip().casefold()) for _kind, value in refs):
        return GROUP
    named = {a.strip().removeprefix("@").casefold() for a in agents}
    for kind, value in refs:
        text = value.strip().removeprefix("@").casefold()
        if kind == "handle" and "@" not in text and (text in named or text.endswith("bot")):
            return AGENT
    if any((label.casefold().split() or [""])[-1] == "bot" for label in o.labels):
        return AGENT
    if "service-sender" in rules.no and (
        any(is_service(a, rules) for a in addresses(o))
        or any(is_service(v, rules) for k, v in refs if k == "email")
    ):
        return ORGANISATION  # with the class off, a service sender is proposed, and the owner's
    return None


# -- the owner -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class OwnerKeys:
    """The owner's identifiers as the rules compare them: addresses case aside, numbers as E.164,
    handles without their service, names as their words in every spelling."""

    emails: frozenset[str] = frozenset()
    phones: frozenset[str] = frozenset()
    handles: frozenset[str] = frozenset()
    names: frozenset[tuple[str, ...]] = frozenset()

    @classmethod
    def of(cls, owner: present.Owner, aliases: Mapping[str, Iterable[str]], prefix: str = "") -> OwnerKeys:
        emails: set[str] = set()
        phones_: set[str] = set()
        handles: set[str] = set()
        refs: list[Ref] = [*owner.refs]
        refs += [("email", e) for e in aliases.get("emails", ())]
        refs += [("phone", p) for p in aliases.get("phones", ())]
        refs += [("handle", h) for h in aliases.get("handles", ())]
        for ref in refs:
            emails |= {k[1] for k in [people_merge._email_key(ref)] if k is not None}
            phones_ |= {k[1] for k in [people_merge._phone_key(ref, prefix)] if k is not None}
            if ref[0] == "handle":
                handles.add(_bare(ref[1]))
        names = {_plain(w) for n in (*owner.names, *aliases.get("names", ())) for w in spellings(n)}
        return cls(
            frozenset(emails), frozenset(phones_), frozenset(handles), frozenset(n for n in names if n)
        )

    def holds_ref(self, ref: Ref, prefix: str = "") -> bool:
        email = people_merge._email_key(ref)
        if email is not None and (email[1] in self.emails or unplussed(email[1]) in self.emails):
            return True
        phone = people_merge._phone_key(ref, prefix)
        if phone is not None and phone[1] in self.phones:
            return True
        return ref[0] == "handle" and _bare(ref[1]) in self.handles

    def holds_name(self, name: str) -> bool:
        return any(_plain(w) in self.names for w in _ordered(name))

    def holds(self, o: Observed, prefix: str = "") -> bool:
        return any(self.holds_ref(ref, prefix) for ref in (o.key, *o.identifiers)) or any(
            self.holds_name(label) for label in o.labels
        )


def unplussed(address: str) -> str:
    """An address without its `+tag`: `ines.nordmann+shop@example.org` is `ines.nordmann@example.org`."""
    local, at, domain = address.partition("@")
    return f"{local.split('+', 1)[0]}{at}{domain}" if at else address


def is_profile(key: Ref) -> bool:
    """Whether an observed person is known by a profile on a network and by nothing stronger."""
    return key[0] == "handle" and (
        BRIDGED.match(key[1]) is not None or key[1].partition(":")[0].casefold() in NETWORKS
    )


def _bare(handle: str) -> str:
    text = handle.strip().removeprefix("@").casefold()
    if handle.strip().startswith("@") and ":" in text:  # a Matrix id: its name, never its server
        return text.split(":", 1)[0]
    return text.split(":", 1)[1] if ":" in text and not text.startswith("http") else text


# -- deciding ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    """What the rules say of one proposal: `yes`, `no` or `for you`, and the rule that said it."""

    proposal: Proposal
    decision: str
    rule: str

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.proposal.id,
            "number": self.proposal.number,
            "decision": self.decision,
            "rule": self.rule,
        }


@dataclass(frozen=True)
class Decided:
    verdicts: list[Verdict]
    rules: Rules

    def of(self, decision: str) -> list[Verdict]:
        return [v for v in self.verdicts if v.decision == decision]

    def counts(self) -> dict[str, Counter[str]]:
        found: dict[str, Counter[str]] = {d: Counter() for d in DECISIONS}
        for v in self.verdicts:
            found[v.decision][v.rule] += 1
        return found

    def to_json(self) -> dict[str, Any]:
        counts = self.counts()
        return {
            "rules": self.rules.to_json(),
            "decisions": {d: sum(c.values()) for d, c in counts.items()},
            "by_rule": {d: dict(c) for d, c in counts.items()},
            "proposals": [v.to_json() for v in self.verdicts],
        }


def decide(
    proposals: Sequence[Proposal],
    rules: Rules,
    owner: OwnerKeys,
    prefix: str = "",
    detached: frozenset[str] = frozenset(),
) -> Decided:
    """Each proposal's verdict by `rules`: a no first (any no rejects), then a yes, else the owner's.
    An observed person two yeses would place with two people is the owner's (`ambiguous`), and so is a
    yes a shown name contradicts (`other-name`), or a name alone gives a profile on a network (`profile`:
    anybody may be called that there); a pair whose line the owner retracted (`detached`) is
    never decided again, neither way."""
    by_observed: dict[Ref, list[Proposal]] = {}
    for p in proposals:
        if p.canonical is not None:
            by_observed.setdefault(p.observed.key, []).append(p)
    first: list[tuple[Proposal, str, str]] = []
    for p in proposals:
        if p.canonical is None:
            first.append((p, OWNER_DECISION, CONTACT))
            continue
        if p.id in detached:
            first.append((p, OWNER_DECISION, DETACHED))
            continue
        no = _no(p, by_observed[p.observed.key], rules, owner, prefix)
        if no is not None:
            first.append((p, NO_DECISION, no))
            continue
        yes = _yes(p, rules)
        if yes is not None and contradicts(p.observed, p.canonical.label):
            first.append((p, OWNER_DECISION, OTHER_NAME))
            continue
        if yes in BY_NAME and is_profile(p.observed.key):
            first.append((p, OWNER_DECISION, PROFILE))
            continue
        first.append((p, YES_DECISION, yes) if yes is not None else (p, OWNER_DECISION, NONE))
    yeses = Counter(p.observed.key for p, decision, _rule in first if decision == YES_DECISION)
    verdicts = [
        Verdict(p, OWNER_DECISION, AMBIGUOUS)
        if decision == YES_DECISION and yeses[p.observed.key] > 1
        else Verdict(p, decision, rule)
        for p, decision, rule in first
    ]
    return Decided(verdicts, rules)


def _no(p: Proposal, siblings: Sequence[Proposal], rules: Rules, owner: OwnerKeys, prefix: str) -> str | None:
    o = p.observed
    names = _names_shown(o, siblings)
    for rule in rules.no:
        if rule == "owner" and owner.holds(o, prefix):
            return rule
        if rule == "service-sender" and any(is_service(a, rules) for a in addresses(o)):
            return rule
        if rule == "name-for-many" and len(names) >= rules.many:
            return rule
        if rule == "role-mailbox" and any(is_role(a, rules) for a in addresses(o)):
            return rule
        if rule == "address-for-several" and len(names) >= 2:
            return rule
    return None


def _names_shown(o: Observed, siblings: Sequence[Proposal]) -> list[str]:
    """The names of the canonical people proposed for `o` that it was shown with, one per name: people
    of one name count once, and a person only an address could spell does not count."""
    found: list[str] = []
    for s in siblings:
        if s.canonical is None or not shown_as(o, s.canonical.label):
            continue
        if not any(one_name(s.canonical.label, label) for label in found):
            found.append(s.canonical.label)
    return found


def _yes(p: Proposal, rules: Rules) -> str | None:
    assert p.canonical is not None
    label = p.canonical.label
    shown = list(p.observed.labels)
    for rule in rules.yes:
        if rule == "same-name" and any(same_name(s, label) for s in shown):
            return rule
        if rule == "surname-first" and any(surname_first(s, label) for s in shown):
            return rule
        if rule == "middle-name" and any(middle_name(s, label) for s in shown):
            return rule
        if rule == "email-spells-name" and any(email_spells(a, label) for a in addresses(p.observed)):
            return rule
        if rule == "work-address" and any(
            work_address(a, p.canonical.refs, label) is not None for a in addresses(p.observed)
        ):
            return rule
    return None


# -- text ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Summary:
    """The counts `--dry-run` prints, and `--auto` after it writes."""

    decided: Decided
    lines: dict[str, int] = field(default_factory=dict)  # `accepted`/`rejected` → lines written


def rows(decided: Decided, dry_run: bool) -> Iterator[str]:
    counts = decided.counts()
    total = len(decided.verdicts)
    flag = " --dry-run" if dry_run else ""
    yield f"people review --auto{flag} · {total} proposal{'' if total == 1 else 's'}"
    width = max(len(d) for d in DECISIONS)
    numbers = max((len(str(sum(c.values()))) for c in counts.values()), default=1)
    for decision in DECISIONS:
        c = counts[decision]
        n = sum(c.values())
        order = (*YES, *NO, *LEFT)
        parts = " · ".join(f"{rule} {c[rule]}" for rule in order if c[rule])
        yield f"  {decision:<{width}}  {n:>{numbers}}{'  ' + parts if parts else ''}"


def placed_line(placed: int, left: int) -> str:
    """The line for the Today page: what the rules placed at the close, what waits for the owner."""
    return f"people: {placed} placed by the rules, {left} for you"
