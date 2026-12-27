### Fixed
- Reading a day with a draft no longer takes longer with every person the record knows. The rule that
  sets no number beside a person's name tried every known name on every sentence, and compiled its
  patterns again each time. It now tries only the names the sentence holds, with the same answer: with
  3,000 names a sentence took 2.7 s and takes 2 ms. The 06:00 close's daily and weekly summaries and
  the Library's pages of days, weeks and journeys read drafts this way.
