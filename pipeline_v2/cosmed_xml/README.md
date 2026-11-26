# cosmed_xml: COSMED tests recovered from the OMNIA XML export

Why: 13 rides had no OMNIA xlsx export. The breath-by-breath data for most of them
exist inside the OMNIA XML export (F:\4TB_Drive_T+J_Final_Participants\bikefit study).

How the XML stores breaths: Test/Trial/Curve1 = base64 -> 4-byte length -> gzip (nested) ->
.NET BinaryFormatter object. One record per breath: time (s) + {parameter GUID: value}.
nrbf.py reads that format (standard library only). Names and dates of birth in the XML are
encrypted; this code never reads or writes them.

Files
- nrbf.py: minimal MS-NRBF reader.
- cosmed_xml.py: decode tests, read STPD/BTPS, derive Rf, VE, VO2, VCO2, RQ, FeO2, FeCO2,
  VO2/kg, METS, PetO2, PetCO2 (formulas in the docstring).
- xml_to_xlsx.py: write one test in OMNIA's xlsx layout (standard template, personal cells
  blank, columns not reproduced left blank, Results sheet cleared, Provenance sheet added).
- validate_against_xlsx.py: for every XML test that also has an OMNIA xlsx, rebuild it and read
  both with notebook 03's own loader; report differences per column.
- make_missing_cosmed.py: rides with no xlsx. Rider identity = the XML subject also holds a test
  that matches one of that rider's OMNIA xlsx to the second; exactly one breath test on the ride
  date is required. Writes new files only; log cosmed_from_xml_log.csv.
- make_pending_cosmed.py: 38-3 and 6-3, whose rider link needs Matthew's confirmation
  (see project doc claude/data_check_2026-11-24.md).

Not reproduced (blank in the new files): VE/VO2, VE/VCO2, EE*, Fat, CHO, PRO and other
derived columns; gender, age, names, DOB.
