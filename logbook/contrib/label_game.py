"""The labelling game, scene mode: a page for a television (`/videos/label`, its JSON twin at
`/videos/label.json`). One scene of the family's videos at a time, large, and three fields under it:
where, when and who. A reader over `review video`'s own queue (`video_review.read`, the open scenes,
the surest proposal first) and a form that writes through its own writer (`video_review.write`).

**Where it runs** (the captain, 16 December 2026). The record and its Library stay on one computer
(ADR 0022); the television is a laptop that opens the Library through Tailscale Serve (the `setup phone`
path), and the tapes' files are on that laptop alone, from Drive. So the page holds **every open scene**
when it opens (`scenes`, in the queue's order), asks **once for the laptop's tape folder**, and plays a
scene from its file there: a file the viewer picked, found by its name and size as the video line holds
them (`file_name`, `bytes`), played by the browser from its own disk (`blob:`), from the scene's start to
its end. Nothing is uploaded, and the record's computer serves no tape. A scene whose file is not in the
folder says so in one sentence (`NOT_HERE`).

**The machine's proposal is not in it**: neither the page nor the twin carries one until the scene is
answered, so the owner's answer is the owner's own.

**An answer** is where (a place of `places.json`, an asset of `assets.json`, else a written place as the
owner wrote it, `video_review.find_place`), when (`1994`, `1994-07`, `summer 1994`, `A..B`,
`video_review.parse_when`) and who (names of people the record already names, comma-separated,
`people.find`: a name comes only from the owner, never from a face), any of the three and at least one.
It is `review video`'s accept with the owner's own place and date, and the people (RFC 0040's amendment
of 16 December 2026): one `attribution/v1` line, `method` `owner`, `source` `manual`, tier 2, its
`extra.proposal` what the machine proposed. The page's script sends it (`serve.Site._label`, through
the phone's gate); while the connection is down it **waits in the browser** (`localStorage`), the
screen counting the answers waiting, and goes when the connection is back. Answered, the scene leaves
the queue, and the page shows the answer and, beside it, the proposal (`answered`).

**Scene mode only.** The second mode of the game, a group of faces the record has not named, waits for
the record to hold face groups: it holds none (a photo's `extra.faces` are names a source wrote, never a
group of the same face across photos).

The page is `serve.Site.page_label`. Its one script (`SCRIPT`) gives the keys: → or n the next scene,
← or b the one before, s skip (the next, unanswered), r play the scene again. Without the script, the
page is one scene and its form, as a page of links."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING, Any

from ..core import assets, people, places
from ..core.store import Logbook

if TYPE_CHECKING:  # loaded when a scene is read, never by `--help`: `videos` imports the Drive adapter
    from . import video_review, videos

READER = "label-game"
MODE = "scene"
NOT_HERE = (
    "This scene's tape is not in the folder chosen on this page, so it cannot be played here, only labelled."
)
CHOOSE = (
    "Choose the folder of tapes on this computer: each scene then plays from its file there,"
    " and nothing is uploaded."
)
NOBODY = "The machine names nobody: who was there comes only from you."


def read(lb: Logbook, at: int = 1, queue: video_review.Queue | None = None) -> dict[str, Any]:
    """The scene at `at` (from 1) of the open queue, without its proposal; `scene` None past the last.
    `ValueError` for a place before the first."""
    from . import video_review

    if at < 1:
        raise ValueError(f"a scene's place in the queue is 1 or more, not {at}")
    queue = queue or video_review.read(lb)
    rows = queue.rows
    row = rows[at - 1] if at <= len(rows) else None
    return {
        "reader": READER,
        "mode": MODE,
        "at": at,
        "of": len(rows),
        "previous": at - 1 if at > 1 else None,
        "next": at + 1 if at <= len(rows) else None,
        "scene": None if row is None else scene_of(row),
        "scenes": [scene_of(r) for r in rows],
    }


def scene_of(row: video_review.Row) -> dict[str, Any]:
    """A row as the game shows it, never its proposal: with the name and the size of its file, by which
    the page finds the file in the folder chosen on the laptop."""
    from . import videos

    return {
        "ref": row.ref,
        "id": row.id,
        "video": row.video.id,
        "name": row.video.name,
        "n": row.n,
        "of": row.of,
        "start": row.start,
        "end": row.end,
        "span": videos.span(row.start, row.end),
        "file_name": file_name(row.video),
        "bytes": row.video.bytes,
    }


def file_name(video: videos.Video) -> str:
    """The video's file name where it came from (a Drive file's own name, `file.name`): what its copy on
    the laptop is called."""
    found = video.payload.get("file")
    name = found.get("name") if isinstance(found, dict) else None
    return str(name) if isinstance(name, str) and name else video.title


def answered(lb: Logbook, ref: str, queue: video_review.Queue | None = None) -> dict[str, Any] | None:
    """The scene `ref`'s standing answer and, beside it, what the machine proposed (the attribution's
    `extra.proposal`); None when it has none."""
    from . import video_review

    queue = queue or video_review.read(lb)
    line = queue.answered.get(ref)
    if line is None:
        return None
    payload = line.get("payload") or {}
    found = payload.get("extra")
    extra: Mapping[str, Any] = found if isinstance(found, dict) else {}
    proposal = extra.get("proposal") if isinstance(extra.get("proposal"), dict) else None
    return {
        "ref": ref,
        "line": str(line["id"]),
        "you": {k: payload.get(k) for k in ("place", "when", "who")},
        "proposal": proposal,
    }


def answer(
    lb: Logbook,
    row: video_review.Row,
    where: str,
    when: str,
    who: str,
    today: date,
) -> video_review.Answer:
    """The owner's answer for `row`, every part checked before anything is written: `ReviewError` for a
    place of neither registry, a date that is not one, a name that is nobody the record names, several
    people, or the owner, or nothing at all."""
    from . import video_review

    found = video_review.Answer(row, "accept")
    if where.strip():
        found.place = video_review.find_place(where, places.read(lb.root), assets.read(lb.root))
    if when.strip():
        dated = video_review.parse_when(when, today)
        found.when = dated.to_json() if dated is not None else None
    if who.strip():
        found.who = people_of(lb, who)
    if found.place is None and found.when is None and not found.who:
        raise video_review.ReviewError("nothing to write: give where, when or who")
    return found


def people_of(lb: Logbook, text: str) -> list[dict[str, Any]]:
    """`text`'s names, comma-separated, each a person the record names (`people.find`): RFC 0037's entity
    references, in the order given, each once."""
    from . import video_review

    report = people.directory(lb)
    out: dict[str, dict[str, Any]] = {}
    for name in (n.strip() for n in text.split(",")):
        if not name:
            continue
        try:
            person = people.find(name, report)
        except people.PersonError as e:
            raise video_review.ReviewError(f"who: {e}") from e
        out.setdefault(
            person.entity,
            {"type": "person", "id": person.entity, "registry": "logbook", "label": person.name},
        )
    return list(out.values())


def row_of(queue: video_review.Queue, ref: str, row_id: str) -> video_review.Row | None:
    """The open row of the scene `ref` with the proposal the page was read with (`Row.id`); None when it
    was answered since or its proposal changed."""
    for row in queue.rows:
        if row.ref == ref and row.id == row_id:
            return row
    return None


def said(part: Mapping[str, Any] | None) -> dict[str, str | None]:
    """An answer's or a proposal's three parts in words, for the page."""
    from . import video_review

    part = part or {}
    place = part.get("place") if isinstance(part.get("place"), dict) else None
    when = part.get("when") if isinstance(part.get("when"), dict) else None
    listed = part.get("who")
    who: list[Any] = listed if isinstance(listed, list) else []
    return {
        "where": None if place is None else str(place.get("label") or place.get("id")),
        "when": None if when is None else video_review._when_text(when),
        "who": ", ".join(str(w.get("label") or w.get("id")) for w in who if isinstance(w, dict)) or None,
    }


def names(lb: Logbook) -> Sequence[str]:
    """Every person the record names, for the who field's list."""
    return sorted(p.name for p in people.directory(lb).known.values())


# -- the page's one script -------------------------------------------------------------------------------

#: the game, named in its policy by hash (`serve.LABEL_CSP`). It reads the open scenes the page holds
#: (`data-scenes`, without proposals) and shows one at a time in place: → or n the next, ← or b the one
#: before, s skip, r the scene again from its start; never while a field has the focus.
#: **The tape folder**, chosen once on the page (`webkitdirectory`): its files matched to the scenes'
#: videos by name (Unicode NFC, case aside: a Mac may hand a name decomposed) and size, a match played
#: as a `blob:` address of the browser's own (the file never leaves the laptop), from the scene's start,
#: paused at its end. **An answer** is put in the browser's waiting list (`localStorage`, so a reload
#: keeps it) and sent from there, oldest first, to the form's own address with `reply=json`: written,
#: it leaves the list and the answer shows beside the machine's proposal; one the record cannot write
#: (a 400, or a 409 that says the scene was answered or changed since: `keep` false) leaves it too, its
#: reason shown, a 400's scene put back to answer again; anything else (no connection, the record busy,
#: a refusal) stays, sent again when the browser is back online and every 15 seconds. The screen says
#: how many answers wait. It sends nothing else: no file, nothing about one.
SCRIPT = r"""
(function(){
var box=document.getElementById("folder"),form=document.querySelector("form.label");
if(!box||!form)return;
var scenes=JSON.parse(box.getAttribute("data-scenes")||"[]");
var at=(parseInt(box.getAttribute("data-at"),10)||1)-1;
var KEY="logbook-label-waiting",files={},urls={},sending=false,timer=null;
var video=document.querySelector("video.scene"),gone=document.getElementById("not-here");
var head=document.getElementById("scene-head"),where=document.getElementById("scene-where");
var pager=document.querySelector("p.pager"),waitP=document.getElementById("waiting");
var last=document.getElementById("last"),input=document.getElementById("tapes"),
found=document.getElementById("found");
function waiting(){try{return JSON.parse(localStorage.getItem(KEY)||"[]");}catch(e){return [];}}
function keep(list){try{localStorage.setItem(KEY,JSON.stringify(list));}catch(e){}}
function key(name,bytes){return String(name).normalize("NFC").toLowerCase()+"/"+bytes;}
var held={};waiting().forEach(function(a){held[a.scene]=1;});
scenes=scenes.filter(function(s){return !held[s.ref];});
function count(){var n=waiting().length;waitP.hidden=n===0;
waitP.textContent=n===1?"1 answer waits in this browser for the record."
:n+" answers wait in this browser for the record.";}
function link(text,to,rel){var a=document.createElement("a");a.textContent=text;a.href="?at="+(to+1);
if(rel)a.rel=rel;a.addEventListener("click",function(e){e.preventDefault();show(to);});return a;}
function seek(){var s=scenes[at];if(!s||video.hidden)return;video.currentTime=s.start;
var p=video.play();if(p&&p.catch)p.catch(function(){});}
function show(i){
if(!scenes.length){head.textContent="No scene waits for an answer.";where.textContent="";
form.hidden=true;
video.hidden=true;gone.hidden=true;pager.textContent="";return;}
at=Math.max(0,Math.min(scenes.length-1,i));var s=scenes[at];form.hidden=false;
head.textContent="Scene "+(at+1)+" of "+scenes.length;
where.textContent=s.name+" · scene "+s.n+" of "+s.of+" · "+s.span;
form.elements.scene.value=s.ref;form.elements.row.value=s.id;form.elements.at.value=at+1;
var f=files[key(s.file_name,s.bytes)];
if(f){if(!urls[s.video])urls[s.video]=URL.createObjectURL(f);video.hidden=false;gone.hidden=true;
if(video.getAttribute("src")!==urls[s.video])video.src=urls[s.video];else seek();}
else{video.pause();video.removeAttribute("src");video.hidden=true;gone.hidden=false;}
pager.textContent="";
if(at>0)pager.appendChild(link("← back",at-1,"prev"));
if(at<scenes.length-1){if(at>0)pager.appendChild(document.createTextNode(" · "));
var sk=link("skip",at+1);sk.id="skip";pager.appendChild(sk);
pager.appendChild(document.createTextNode(" · "));
pager.appendChild(link("next →",at+1,"next"));}
history.replaceState(null,"","?at="+(at+1));}
function beside(you,machine,error){last.textContent="";last.hidden=false;
if(error){var p=document.createElement("p");p.textContent=error;last.appendChild(p);return;}
[["You said",you,"—"],["The machine proposed",machine,
"The machine names nobody: who was there comes only from you."]].forEach(function(c){
var sec=document.createElement("section"),h=document.createElement("h2"),
dl=document.createElement("dl");h.textContent=c[0];
sec.appendChild(h);if(!c[1]){var q=document.createElement("p");q.className="mute";
q.textContent="The machine had nothing to go on.";sec.appendChild(q);}
else[["where","Where"],["when","When"],["who","Who"]].forEach(function(k){
var dt=document.createElement("dt"),dd=document.createElement("dd");
dt.textContent=k[1];dd.textContent=c[1][k[0]]||(k[0]==="who"?c[2]:"—");dl.appendChild(dt);
dl.appendChild(dd);});
sec.appendChild(dl);last.appendChild(sec);});}
function later(){if(!timer)timer=setTimeout(function(){timer=null;send();},15000);}
function done(){var w=waiting();w.shift();keep(w);count();}
function send(){if(sending)return;var w=waiting();count();if(!w.length)return;sending=true;var a=w[0],
body=new URLSearchParams();
["scene","row","at","where","when","who"].forEach(function(k){body.append(k,a[k]||"");});
body.append("reply","json");
fetch(form.getAttribute("action"),{method:"POST",body:body,credentials:"same-origin",headers:{
"Accept":"application/json"}})
.then(function(r){var json=(r.headers.get("Content-Type")||"").indexOf("application/json")===0;
return(json?r.json():Promise.resolve(null)).then(function(d){return{r:r,d:d};});})
.then(function(x){sending=false;
if(x.r.ok&&x.d){done();beside(x.d.answered.you,x.d.answered.proposal);send();return;}
if(x.d&&x.d.keep===false){done();beside(null,null,x.d.error);
if(x.r.status===400&&a.s){scenes.splice(at,0,a.s);show(at);
form.elements.where.value=a.where;form.elements.when.value=a.when;form.elements.who.value=a.who;}send();
return;}
later();})
.catch(function(){sending=false;count();later();});}
form.addEventListener("submit",function(e){e.preventDefault();var s=scenes[at];if(!s)return;
var w=waiting();w.push({scene:s.ref,row:s.id,at:String(at+1),where:form.elements.where.value,
when:form.elements.when.value,who:form.elements.who.value,s:s});keep(w);
form.elements.where.value="";form.elements.when.value="";form.elements.who.value="";
scenes.splice(at,1);show(at);send();});
input.addEventListener("change",function(){for(var u in urls)URL.revokeObjectURL(urls[u]);files={};
urls={};
for(var i=0;i<input.files.length;i++){var f=input.files[i];files[key(f.name,f.size)]=f;}
var seen={},n=0,all=0;scenes.forEach(function(s){if(seen[s.video])return;seen[s.video]=1;all++;
if(files[key(s.file_name,s.bytes)])n++;});
found.textContent=n+" of "+all+" tapes found in this folder, by name and size.";show(at);});
video.addEventListener("loadedmetadata",seek);
video.addEventListener("timeupdate",function(){var s=scenes[at];
if(s&&video.currentTime>=s.end)video.pause();});
document.addEventListener("keydown",function(e){var t=e.target,tag=t&&t.tagName;
if(e.altKey||e.ctrlKey||e.metaKey)return;
if(tag==="INPUT"||tag==="TEXTAREA"||tag==="SELECT"||tag==="BUTTON")return;
var k=e.key;
if(k==="ArrowRight"||k==="n"||k==="s"){e.preventDefault();show(at+1);}
else if(k==="ArrowLeft"||k==="b"){e.preventDefault();show(at-1);}
else if(k==="r"){e.preventDefault();seek();}});
window.addEventListener("online",send);
box.hidden=false;show(at);send();
})();
"""
