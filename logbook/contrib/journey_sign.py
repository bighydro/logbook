"""A journey signed from the Library in one act: `/journeys/FIRST/LAST/sign` (RFC 0034 amendment 6).

The page is what `logbook day sign --journey ID --dry-run` prints (`sign_run.plan`): every day of the
journey, what signing would write on it or why it is left out, the promises made that day that are still
open, each day a link to its Day; and one button. The button's form carries the digest of the pages
shown, always: the server signs exactly those (`sign`, through `sign_run.sign` with `expect`), or
nothing when one changed since. Days whose usual sources are not all in are left out unless the owner
asks for them (`?unready=1`), as `--include-unready` does. No page is changed by reading this one.

`line` is the sentence the journey's page carries (how many of its days are signed, and the way here),
and `total` the one count of days signed: `progress.days_signed`, what `logbook show progress` counts,
a count and never a score (RULES 7: no percentage, no bar, no streak).

The signatures speak for every line of a page, so only a page that reads every tier offers them: one
through a gate, and an exported site, has neither the link nor the page. The journeys' bounds are read
as the count reads them (`progress.journeys_kept`), so a long track is not derived for every request."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape
from typing import TYPE_CHECKING

from ..core import day_start, policy
from . import progress, sign_run

if TYPE_CHECKING:
    from .serve import Site

EN_DASH = "\u2013"
POST = "/journeys/sign"  # the page's form (`serve.JOURNEY_SIGN_PATH`)
WRITES = "Sign writes one signature per day listed to be signed; nothing else here does"
STYLE = "form.sign-journey{margin:1.2rem 0}ol.sign-days p{margin:.2rem 0}"


def path(trip: str) -> str:
    """The signing page of the journey `trip` (`trip:FIRST:LAST`)."""
    _, first, last = trip.split(":")
    return f"/journeys/{first}/{last}/sign"


def offered(site: Site) -> bool:
    """Whether this site signs journeys: the owner's own, reading every tier."""
    return not site.static and site.tiers is None


def _today(site: Site) -> str:
    return day_start.of(site.lb.meta).today(site.now()).isoformat()


def total(site: Site) -> str:
    """The days signed out of the record's days, in words; empty for an exported site, a gate that does
    not read signatures (tier 1), and a record with no day."""
    if site.static or (site.tiers is not None and 1 not in {int(t) for t in site.tiers}):
        return ""
    found = progress.days_signed(site.lb, _today(site), site.tiers)
    return f"{found.signed:,} of {found.days:,} days signed" if found.days else ""


def line(site: Site, trip: str, until: str) -> str:
    """On the journey's page: its days signed, the record's, and the link to sign it. A day that is not
    over is not one to sign yet, so it is not counted."""
    if not offered(site):
        return ""
    _, first, _last = trip.split(":")
    found = progress.days_signed(site.lb, _today(site), site.tiers)
    days = sign_run.span(first, until, _today(site))
    if not days:
        return ""
    signed = sum(1 for day in days if day in found.on)
    word = "Sign this journey" if signed < len(days) else "See its signatures"
    return (
        f'<p id="sign">This journey: {signed:,} of {len(days):,} days signed. '
        f"{site.link(word, path(trip))}</p>\n"
        f'<p class="mute">The whole record: {escape(total(site))}.</p>\n'
    )


def plan(site: Site, trip: str, unready: bool) -> sign_run.Run:
    return sign_run.plan(
        site.lb,
        sign_run.JOURNEY,
        trip,
        today=_today(site),
        include_unready=unready,
        found=progress.journeys_kept(site.lb, None, site.airports),
    )


def page(site: Site, first: str, last: str, unready: bool) -> str:
    """The signing page; `sign_run.RunError` for a journey the record does not derive."""
    trip = f"trip:{first}:{last}"
    run = plan(site, trip, unready)
    counts = run.counts()
    writes = sum(counts[s] for s in sign_run.WRITES)
    left = counts[sign_run.NOT_READY]
    out = [
        f"<h1>Sign this journey <small>{escape(first)} {EN_DASH} {escape(last)}</small></h1>\n",
        f'<p class="pager">{site.link("← the journey", f"/journeys/{first}/{last}")}</p>\n',
    ]
    if writes:
        again = counts[sign_run.RESIGN]
        said = f"Sign {_days(writes)}"
        out.append(
            "<p>Your signature says you have read these days and they are right. What a model or a rule"
            " wrote in pencil is never confirmed, and no promise is closed.</p>\n"
            f'<form class="sign-journey" method="post" action="{POST}">'
            f'<input type="hidden" name="id" value="{escape(trip)}">'
            f'<input type="hidden" name="expect" value="{run.digest}">'
            f'<input type="hidden" name="unready" value="{"1" if unready else ""}">'
            '<input type="hidden" name="act" value="sign">'
            f"<button>{said}</button></form>\n"
        )
        if again:
            out.append(f'<p class="mute">{_days(again)} signed before and changed since, signed again.</p>\n')
    elif run.days and not left:
        out.append("<p>Every day of this journey is signed.</p>\n")
    elif counts[sign_run.UNCHANGED]:
        out.append("<p>Every day that is ready is signed.</p>\n")
    else:
        out.append("<p>No day of this journey can be signed here yet.</p>\n")
    if left:
        out.append(
            f"<p>{_days(left)} left out: a usual source has not delivered."
            f" {site.link('Include them', f'{path(trip)}?unready=1')}</p>\n"
        )
    elif unready:
        out.append(f"<p>{site.link('Leave out the days with a source missing', path(trip))}</p>\n")
    said = total(site)
    if said:
        out.append(f'<p class="mute">The whole record: {escape(said)}.</p>\n')
    out.append('<h2>Its days</h2>\n<ol class="shelf sign-days">\n')
    for d in run.days:
        out.append(
            f'<li><p class="head">{site.link(d.day, f"/day/{d.day}")}</p>\n'
            f'<p class="facts">{escape(sign_run.day_text(d))}</p></li>\n'
        )
    out.append("</ol>\n")
    return site.document(f"sign {first} {EN_DASH} {last}", "".join(out), style=STYLE, writes=WRITES)


def _days(n: int) -> str:
    return f"{n:,} day{'' if n == 1 else 's'}"


def sign(site: Site, form: Mapping[str, str]) -> str:
    """The form's act, under the server's hold of the writer lock: the journey signed through
    `sign_run.sign` with the digest of the pages the form's page showed. The journey's page to go back
    to. `sign_run.Changed` when a page changed since; `ValueError` for anything else refused."""
    trip, expect = form.get("id", ""), form.get("expect", "").strip()
    if form.get("act") != "sign" or not expect:
        raise ValueError("the form names the act, sign, and the pages it showed (expect); nothing was signed")
    if not offered(site):
        raise ValueError(
            "a journey is signed only where every line of its days is read; nothing was signed here"
        )
    policy.refuse_bad_owner(site.lb.root, "nothing is signed")
    sign_run.sign(
        site.lb,
        sign_run.JOURNEY,
        trip,
        expect=expect,
        include_unready=form.get("unready") == "1",
        today=_today(site),
        found=progress.journeys_kept(site.lb, None, site.airports),
    )
    return path(trip).removesuffix("/sign") + "#sign"
