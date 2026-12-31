# A folder of photos

No account and no export: a folder of pictures on this machine, however it got there (a cable, AirDrop,
a memory card, a download from iCloud), becomes one `photo/v1` line per picture or video (RFC 0002).

```bash
logbook add ~/Pictures/2026                    # every subfolder too
logbook add ~/Pictures/2026 --dry-run          # count against the record, write nothing
logbook add ~/Pictures/2026 --attachments      # and keep a copy of each file in the record
logbook add ~/Pictures/2026 --since 2026-03-01 # only what was taken from this day on
logbook add photo-folder ~/Downloads           # the pictures in a folder that holds other things too
logbook day 2026-03-01                         # read a day of them back
```

## Which folder is one

`logbook add` takes a folder for a folder of photos when it holds pictures and no other reader knows
it, and none of an export's files is beside them (`.json`, `.html`, `.csv`, `.txt`, a database). Only
the folder you name is asked: the pictures inside an export are left to the export's own reader. For a
mixed folder, `add` says how many pictures it saw and the command that reads them. Hidden files and
the inside of a photo library's bundle (`Photos Library.photoslibrary`) are never read; for that one
see [Apple Photos](photos.md).

## The line

| Field | Where it comes from |
|---|---|
| `raw_id`, `asset_id`, `content_hash` | the file's SHA-256: a folder moved, renamed or added again writes nothing, and one picture in two subfolders is one line |
| `at` | the first of: the camera's capture time; a date and time in the file's name; the file's own time |
| `lat`, `lon`, `camera` | what the camera wrote, when it did |
| `media`, `duration_s`, `live_photo` | image or video, a video's length, a still with its motion half (a video of the same name, six seconds at most) |
| `provenance` | `camera`, `screenshot`, `received` or `other`, by RFC 0002's rule |
| `extra.taken_from` | `camera`, `camera_clock`, `file_name` or `file_time` |
| `extra.media` | the file's path below the folder, its digest, size and type |

The metadata is read from JPEG, HEIC, AVIF, PNG, WebP, TIFF, DNG and the TIFF-based raw formats, MOV and
MP4, with nothing installed. Other types (GIF, CR3, AVI) are lines too, timed by name or file.

## When the time is uncertain

`add` counts every picture not timed by the camera with a known time zone:

- `whose camera wrote no time zone, read in the record's`: older cameras write a clock and no zone. A
  photo taken abroad is then off by the difference, unless its GPS stamp settles the zone.
- `timed by the file's name`: `Screenshot 2026-03-01 at 10.12.00.png`, `20260301_101200.jpg`.
- `timed by the file`: nothing better was there, as with most pictures a messenger saved. This is often
  the hour the file was copied, so such pictures can land on the wrong day.

## The pictures themselves

A line points at its picture and does not hold it, so keep the folder. The Day page then counts the
photos and draws none. With `--attachments` a copy of every file goes into the record's `attachments/`
and the page draws them: JPEG, PNG, GIF, WebP and HEIC, which is what most iPhones take
([an iPhone's photos](../serve.md#an-iphones-photos): a Mac draws them as it is, Windows and Linux need
one extra). A video is kept but only counted. Forgot it the first time? Add the same folder again with
`--attachments`: no line is written twice, the copies are kept, and the page draws them. `add` calls the folder deletable only once the record
holds every file in it.
