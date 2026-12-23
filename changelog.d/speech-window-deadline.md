### Fixed
- `videos infer` and `transcribe`: one window of speech may take two minutes plus twice its own length; past that it is heard once more carefully (temperature 0, no previous text), then given up and counted (`speech windows timed out`), so a Whisper loop that stops moving no longer holds a run, or the video job's queue. The limit needs SIGALRM: macOS and Linux, on the main thread.
