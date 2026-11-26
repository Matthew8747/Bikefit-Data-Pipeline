# borg_v2.xlsx: provenance

Made 24 Nov 2026. `borg.xlsx` (repo, commit 046626b) is unchanged.

## Source
- `borg.xlsx`: the repo copy, 51 riders, with session-3 Borg values for 36 riders (the dissertation cut-off).
- The "Borg Scale" sheet of the study's participant-tracking workbook (supplied by Matthew on 24 Nov 2026). It has the same layout and the same rider order, and includes session-3 values for later rides. The other sheets of that workbook hold personal contact details and were not copied.

## How borg_v2.xlsx was built
- It starts from `borg.xlsx`. Only cells that were blank in `borg.xlsx` were filled, from the tracking sheet: 53 cells.
  - Session-3 Borg at 4, 9, 14 and 19 min for riders 2, 6, 8, 13, 16, 18, 34, 38, 41, 44 and 48.
  - Rider 17: session-3 Borg at 4, 9 and 14 min only. 19 min is blank in the source.
  - Session notes (column O) for riders 6, 8, 17, 18, 34 and 48.
- Every value already in `borg.xlsx` matches the tracking sheet, with four exceptions. In the tracking sheet, Excel had turned the session-2 power-drop times of riders 7 ("11, 13"), 11 ("9, 18"), 28 ("10, 14") and 41 ("2, 3") into dates. borg_v2 keeps the original text from `borg.xlsx`.

## Result (parsed the same way as notebooks/02_borg_rpe.ipynb)
- 51 riders. 51 have session-2 Borg values and 48 have session-3 values. Riders 27, 28 and 29 dropped out before session 3.
- 393 values, all between 2 and 10 in steps of 0.5.
- Borg at 19 min: session 2 has 50 riders and session 3 has 46. 45 riders are paired.

## Values not recorded (left blank; nothing filled in)
- Rider 43, session 2, 19 min: the sheet has "X", and the power-drop column says "stopped at 14 mins". The trial was stopped at 14 min.
- Rider 17, session 3, 19 min: blank in the source. The session note records a bike restart at 2:30 and a Moxy software crash. No reason is given for the missing rating.
- Rider 42, session 3, 19 min: blank in the source, with no note.
