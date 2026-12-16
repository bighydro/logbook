### Fixed
- `videos infer` no longer loses a frame whose answer ran past the vision model's token limit (about one
  in three on a real tape, #501): a video frame's answer may run to 512 tokens, an answer cut off keeps
  its complete fields, and a frame that still gives nothing is asked once more with a shorter prompt.
  Each way a frame gives nothing is counted apart, and the shape of each such answer, none of its words,
  is kept in `state/videos-frames.jsonl`. The inference key changes, so a file is read again only when
  it is fetched again (`videos fetch --again`).
