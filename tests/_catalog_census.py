"""One place that knows how big the curated catalog is meant to be.

Several suites assert the record count as a guard against accidental
duplication or loss. Before this module each of them hard-coded its own number,
so every authorised catalog batch broke unrelated tests and the fix was to edit
the same figure in several files - which is exactly how a real duplication
would get waved through.

Raise ``EXPECTED_RECORD_COUNT`` deliberately, in the same commit as the records
that justify it, and leave the history below intact so the growth is auditable.
"""

from __future__ import annotations

# 140 : accepted 15-song expansion + Holiday genre (Dev 7cd292a9, 2026-12-08)
# 144 : Batch D, four funk songs                      (2026-12-08)
# 151 : Batch E, seven soul/R&B and pop ballads       (2026-12-08)
# 160 : Batch F, nine jazz blues                      (2026-12-08)
# 164 : Batch G, four further jazz standards          (2026-12-08)
# 166 : Batch H, two new Latin songs (four were adds)  (2026-12-08)
# 170 : Batch I, three reggae + one rock               (2026-12-08)
#       -> the 35-title expansion complete: 30 new records,
#          5 genre additions, which is what the audit predicted.
# 171 : Santa Claus Is Comin' to Town, Holiday backlog item 1 of 2 (2026-12-17)
# 172 : It's Beginning to Look a Lot Like Christmas, backlog item 2 of 2 (2026-12-17)
EXPECTED_RECORD_COUNT = 172
