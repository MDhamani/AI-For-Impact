# Demo samples

Hand-made by Claude for the dashboard demo, with fictional parties. They are not the benchmark.
Packet IDs are opaque (`demo-NN`) so a reviewer can't read the defect off the ID; this table is the mapping.
Each row names the defect planted and the codes the pre-scan flags (`tests/test_samples.py` checks the last column).

| File | Planted defect | Pre-scan flags |
| --- | --- | --- |
| demo-01.json | none | none |
| demo-02.json | none (no support ordered) | none |
| demo-03.json | D1: packet filed 44 days after the petition | D1 |
| demo-04.json | D2: no Verified Waiver | D2 |
| demo-05.json | D4: support ordered, no worksheet | D4 |
| demo-06.json | D5: respondent didn't sign the worksheet | D5 |
| demo-07.json | D7: case number on the decree differs | D7 |
| demo-08.json | D13: arrearage, no Notice of Judgment | D13 |
| demo-09.json | D13: lump-sum judgment phrased outside the three categories | none (missed) |
| demo-10.json | D7: petitioner name on the decree has a typo (Castelalno) | D7 |
