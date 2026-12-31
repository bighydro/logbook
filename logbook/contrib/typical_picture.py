"""One picture of the typical year to send to a friend: `/life/typical-year/picture`, and the picture alone at
`/life/typical-year.svg`.

The picture says a few of the page's sentences in the owner's own voice ("Around 23 June I am near Bergen")
over the years as squares, a square a week. It is made for somebody else's eyes, so it holds less than the
page does:

- **No place of the owner's own.** The rules run over the same days with every name from `places.json` taken
  out (`Table.open_names`): a spot is `near` the city of a large airport, or one spot in its country. A
  home is only ever `home`. No coordinate is in it, drawn or hidden.
- **No sentence about how long home stands empty** (`KEPT_BACK`), and none about a winter missed.
- **The owner sees it first.** The page shows the picture as it will be sent, and each sentence can be left
  out; the next one takes its place. What is left out is in the address (`?without=`), and nothing is written.

Nothing is sent from here. The button turns the picture into a PNG inside the browser and hands it to the
device's own share sheet, or saves it where there is none. Without a script the SVG can be saved instead: it
carries its two faces inside, so it looks the same everywhere and asks nobody for anything. An exported site
has neither page nor picture."""

from __future__ import annotations

import base64
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from html import escape
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from ..core import places as registry_of_places
from ..core.flights import Airports
from ..core.store import Logbook
from . import door_life, doors, typical_year

if TYPE_CHECKING:
    from .serve import Site

PATH, SVG_PATH = f"{typical_year.PATH}/picture", f"{typical_year.PATH}.svg"
LINK = "A picture to share"
FILE = "my-typical-year.png"

WIDTH, HEIGHT, EDGE = 1080, 1350, 80  # four to five, which a phone and a chat show whole
SIZE, LEAD, GAP = 50, 58, 27  # a sentence's type, its lines, and the space either side of a hairline
MOST = 5  # sentences, when they fit
ROWS = 10  # the last years drawn
KEPT_BACK = ("home stays", "a winter skipped")
# the sentences somebody else enjoys most come first; a rule not named here comes after these
FIRST = (
    "the same days",
    "a feast",
    "every year",
    "the fullest month",
    "the camera day",
    "easter",
    "a month abroad",
    "a script",
    "laps",
    "latitude",
    "furthest",
)
# Instrument Serif's advance widths, space to tilde, in thousandths of the type size (from the face served)
WIDE = (
    170, 237, 371, 635, 417, 590, 579, 233, 340, 340, 444, 531, 217, 430, 213, 258, 460, 249, 404, 371, 393,
    382, 404, 364, 433, 402, 213, 217, 531, 531, 531, 317, 660, 457, 478, 480, 530, 453, 408, 521, 546, 249,
    249, 496, 413, 665, 540, 540, 466, 540, 513, 407, 461, 536, 457, 651, 546, 477, 427, 325, 258, 325, 433,
    376, 354, 399, 443, 339, 457, 355, 288, 402, 470, 223, 215, 451, 220, 704, 470, 408, 444, 442, 318, 308,
    259, 454, 393, 597, 385, 401, 353, 318, 252, 318, 531,
)  # fmt: skip
OTHER_WIDE = 580  # a letter with an accent, or of another face: never too narrow
COLOURS = {"home": "#BFD0C6", "away": "#5E8C78", "abroad": "#C2542D", None: "#E3DED3"}
VOICE = (  # the owner's own voice, in this order
    (r"\b[Yy]ou are\b", "I am"),
    (r"\b[Yy]ou were\b", "I was"),
    (r"\b[Yy]ou\b", "I"),
    (r"\bYour\b", "My"),
    (r"\byour\b", "my"),
)


def read(lb: Logbook, airports: Airports | None = None, tiers: Sequence[int] | None = None) -> dict[str, Any]:
    """What the picture may say, best first, and the weeks it draws."""
    t = typical_year.table(typical_year.points(lb, tiers), registry_of_places.read(lb.root), airports)
    t = replace(t, names=t.open_names)
    found = [f for f in typical_year.findings(t) if f.rule not in KEPT_BACK]
    order = {rule: n for n, rule in enumerate(FIRST)}
    found.sort(key=lambda f: order.get(f.rule, len(order)))
    # one sentence of a rule before the second one of any
    seen: list[str] = []
    for f in found:
        seen.append(f.rule)
    turn = {id(f): seen[:n].count(f.rule) for n, f in enumerate(found)}
    found.sort(key=lambda f: turn[id(f)])
    ids: dict[str, str] = {}
    for f in found:
        name = f.rule.replace(" ", "-")
        ids[f"{name}-2" if name in ids else name] = mine(f.text)
    return {
        "sentences": ids,
        "weeks": [y for y in typical_year.weeks(t) if y["year"] in t.years][-ROWS:],
        "since": t.years[0] if t.years else None,
        "until": t.years[-1] if t.years else None,
    }


def mine(text: str) -> str:
    """A sentence of the page as its owner would say it."""
    for said, own in VOICE:
        text = re.sub(said, own, text)
    return text


def width(text: str, size: float = SIZE) -> float:
    return sum(WIDE[ord(c) - 32] if " " <= c <= "~" else OTHER_WIDE for c in text) * size / 1000


def wrap(text: str, room: float = WIDTH - 2 * EDGE, size: float = SIZE) -> list[str]:
    """The sentence in as few lines as fit, and those about as long as each other, so no word is left
    alone on the last one. A word longer than a line keeps one of its own."""
    lines = _lines(text, room, size)
    while len(lines) > 1 and room > 100:
        room -= 20
        if (
            len(closer := _lines(text, room, size)) > len(lines)
            or max(width(one, size) for one in closer) > room
        ):
            break
        lines = closer
    return lines


def _lines(text: str, room: float, size: float) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and width(f"{lines[-1]} {word}", size) <= room:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def chosen(data: Mapping[str, Any], without: Sequence[str] = ()) -> list[str]:
    """The ids of the sentences on the picture: the best ones not left out, as many as fit over the weeks."""
    room = HEIGHT - 2 * EDGE - 150 - _weeks_height(len(data["weeks"])) - 20
    out: list[str] = []
    for one, text in data["sentences"].items():
        if one in without:
            continue
        need = len(wrap(text)) * LEAD + 2 * GAP
        if need > room or len(out) == MOST:
            continue
        out.append(one)
        room -= need
    return out


def _weeks_height(years: int) -> int:
    return years * 30 + 140


def picture(data: Mapping[str, Any], without: Sequence[str] = ()) -> str:
    """The picture, one SVG with its faces inside. It names nothing a reader of the sentences does not see."""
    those = [data["sentences"][one] for one in chosen(data, without)]
    face = "".join(
        f'@font-face{{font-family:"{family}";src:url(data:font/woff2;base64,'
        f'{base64.b64encode(doors.font_bytes(name) or b"").decode()}) format("woff2")}}'
        for name, family in (("instrument-serif.woff2", "Instrument Serif"), ("inter.woff2", "Inter"))
    )
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}"'
        f' viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="My typical year">\n'
        f"<style>{face}"
        '.s{font-family:"Instrument Serif",Georgia,serif;fill:#16181D}'
        ".n{font-family:Inter,system-ui,sans-serif;font-size:24px;fill:#62666D}</style>\n"
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#F4F1EA"/>\n'
        f'<text class="s" x="{EDGE - 4}" y="{EDGE + 80}" font-size="112">My typical year</text>\n'
    ]
    y = EDGE + 150
    for n, text in enumerate(those):
        if n:
            out.append(f'<rect x="{EDGE}" y="{y}" width="{WIDTH - 2 * EDGE}" height="2" fill="#E3DED3"/>\n')
        y += GAP
        for line in wrap(text):
            y += LEAD
            out.append(f'<text class="s" x="{EDGE}" y="{y - 14}" font-size="{SIZE}">{escape(line)}</text>\n')
        y += GAP
    top = HEIGHT - EDGE - _weeks_height(len(data["weeks"])) + 20
    left = EDGE + 74
    step = (WIDTH - EDGE - left) / 53
    for m, month in enumerate(typical_year.MONTHS):
        out.append(f'<text class="n" x="{left + m * 53 * step / 12:.0f}" y="{top + 20}">{month[:3]}</text>\n')
    top += 38
    for n, year in enumerate(data["weeks"]):
        row = top + n * 30
        out.append(f'<text class="n" x="{EDGE}" y="{row + 20}">{year["year"]}</text>\n')
        for w, kind in enumerate(year["weeks"]):
            out.append(
                f'<rect x="{left + w * step:.1f}" y="{row}" width="{step - 3:.1f}" height="25" rx="3"'
                f' fill="{COLOURS[kind]}"/>'
            )
        out.append("\n")
    y, x = HEIGHT - EDGE - 8, float(EDGE)
    key: list[tuple[str | None, str]] = [("home", "home"), ("away", "away"), ("abroad", "abroad")]
    if any(None in year["weeks"] for year in data["weeks"]):
        key.append((None, "no record"))
    for kind, said in key:
        out.append(f'<rect x="{x:.0f}" y="{y - 19}" width="22" height="22" rx="3" fill="{COLOURS[kind]}"/>')
        out.append(f'<text class="n" x="{x + 32:.0f}" y="{y}">{said}</text>\n')
        x += 32 + len(said) * 14 + 30
    out.append(
        f'<text class="n" x="{WIDTH - EDGE}" y="{y}" text-anchor="end">made with Logbook</text>\n</svg>\n'
    )
    return "".join(out)


# -- the page ---------------------------------------------------------------------------------------------

# the picture as it is on the page, drawn once more at its own size: nothing is asked of any server
SCRIPT = (
    """
(function(){
var img=document.querySelector('img.picture'),b=document.querySelector('button.share'),
s=document.querySelector('p.shared');if(!img||!b)return;b.hidden=false;
function file(done){var c=document.createElement('canvas');c.width=WIDTH;c.height=HEIGHT;
img.decode().then(function(){c.getContext('2d').drawImage(img,0,0,c.width,c.height);
c.toBlob(done,'image/png')},function(){s.textContent='The picture could not be made here. Save it below.'})}
function save(blob){var a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='FILE';
a.click();setTimeout(function(){URL.revokeObjectURL(a.href)},60000);s.textContent='Saved as FILE.'}
var ready=null;file(function(blob){ready=blob});
b.addEventListener('click',function(){if(!ready){file(function(blob){ready=blob;save(blob)});return}
var f=new File([ready],'FILE',{type:'image/png'});
if(navigator.canShare&&navigator.canShare({files:[f]})&&matchMedia('(pointer:coarse)').matches){
navigator.share({files:[f]}).catch(function(e){if(e.name!=='AbortError')save(ready)})}else save(ready)})
})();
""".replace("WIDTH", str(WIDTH))
    .replace("HEIGHT", str(HEIGHT))
    .replace("FILE", FILE)
)

STYLE = """
.typical-picture img.picture{display:block;width:100%;max-width:27rem;height:auto;border-radius:12px;
border:1px solid var(--line, #E3DED3);margin:0 0 20px}
.typical-picture button.share{font:inherit;font-weight:500;min-height:48px;padding:0 24px;border:0;
border-radius:24px;background:var(--ink, #16181D);color:var(--paper, #F4F1EA);cursor:pointer}
.typical-picture p.shared{min-height:1.5em;margin:8px 0 0}
.typical-picture h2{margin:36px 0 4px}
.typical-picture ul{list-style:none;padding:0;margin:0 0 20px;max-width:44rem}
.typical-picture li{display:flex;gap:16px;align-items:center;justify-content:space-between;
border-top:1px solid var(--line, #E3DED3);padding:6px 0}
.typical-picture li:first-child{border-top:0}
.typical-picture li a{flex:none}
.typical-picture a{display:inline-flex;align-items:center;min-height:44px}
@media(max-width:600px){.typical-picture h1{font-size:46px}}
"""


def left_out(params: Mapping[str, str]) -> list[str]:
    """The ids in `?without=`, those of its shape; one the picture does not know changes nothing."""
    return [one for one in (params.get("without") or "").split(",") if re.fullmatch(r"[a-z0-9-]{1,40}", one)]


def data_of(site: Site) -> dict[str, Any]:
    tiers = None if site.tiers is None else tuple(sorted({int(t) for t in site.tiers}))
    return site.shared(("typical picture", tiers), lambda: read(site.lb, site.airports, tiers))


def page(site: Site, params: Mapping[str, str]) -> str:
    script = None
    try:
        data, without = data_of(site), left_out(params)
        if data["sentences"]:
            body, script = _body(site, data, without), SCRIPT
        else:
            body = (
                '<p class="empty">There is no picture yet: your typical year has nothing to say so far.</p>\n'
            )
    except registry_of_places.PlaceError as e:
        body = f'<p class="empty">{escape(str(e))}</p>\n'
    out = (
        '<div class="door-life typical-picture">\n'
        f"<p>{door_life._a(site, '← Your typical year', typical_year.PATH)}</p>\n"
        f"<h1>{escape(LINK)}</h1>\n{body}</div>\n"
    )
    return doors.page(site, doors.LIFE, LINK, out, style_=door_life.STYLE + STYLE, script=script)


def _address(path: str, without: Sequence[str]) -> str:
    return f"{path}?without={quote(','.join(without), safe=',')}" if without else path


def _body(site: Site, data: Mapping[str, Any], without: Sequence[str]) -> str:
    on = chosen(data, without)
    src = escape(site.href(_address(SVG_PATH, without)) or "")
    out = [
        f'<img class="picture" src="{src}" width="{WIDTH}" height="{HEIGHT}"'
        ' alt="My typical year: the sentences below, over the years as squares, a square a week">\n'
        '<button class="share" type="button" hidden>Share or save the picture</button>\n'
        '<p class="shared" role="status"></p>\n'
        "<p>It names countries and large cities nearby. Your home, your own places and exact spots are not"
        " in it. It does show about when you are usually away.</p>\n"
        "<h2>What it says</h2>\n<ul>\n"
    ]
    for one in on:
        link = door_life._a(site, "Leave out", _address(PATH, [*without, one]))
        out.append(f"<li><span>{escape(data['sentences'][one])}</span>{link}</li>\n")
    out.append("</ul>\n")
    if without:
        out.append(f"<p>{door_life._a(site, 'Start again with all of them', PATH)}</p>\n")
    out.append(
        f'<p class="prov"><a href="{src}" download="my-typical-year.svg">Save it as a drawing (SVG)</a></p>\n'
    )
    return "".join(out)
