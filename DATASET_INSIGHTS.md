# Dataset reconciliation insights

## Source-to-application count reconciliation

| Dataset table | Rows in SQL | Rows in application | Decision |
|---|---:|---:|---|
| states | 37 | 37 | Keep all source rows |
| lga | 25 | 25 | Keep all; all are Delta State (`state_id=25`) |
| ward | 263 | 263 | Keep all; source LGA code resolves |
| polling_unit | 272 | 102 | Keep 102 identifiable units; omit 170 coordinate-only placeholders |
| party | 9 | 9 | Keep all source parties |
| announced_pu_results | 150 | 150 | Keep every source result row |
| announced_lga_results | 225 | 225 | Keep separately for comparison |

## Polling-unit placeholder criteria

The 170 records (unique IDs 110–279) have:

- blank polling-unit number;
- blank polling-unit name;
- blank polling-unit description;
- `polling_unit_id = 0`;
- `ward_id = 0`;
- `lga_id = 0`;
- `uniquewardid = 0`;
- coordinate values only.


## Relationship correction

The source uses `polling_unit.uniquewardid` to point to `ward.uniqueid`. The importer uses that unique record key rather than relying on the non-unique/redundant `ward_id` code.

One identified row has a mismatch:

| Polling-unit unique ID | Source LGA code | Ward unique ID | Ward | Correct LGA code | Correct LGA |
|---:|---:|---:|---|---:|---|
| 16 | 7 | 59 | Oghara I | 6 | Ethiope West |

The relationship is corrected from the authoritative ward record. All 102 identified units then have a valid Ward and LGA relationship.

## Results coverage

- 150 `announced_pu_results` rows reference 18 distinct valid polling units.
- Every result reference points to one of the 102 retained polling units.
- Duplicate party entries are preserved because the assessment requests summing all recorded polling-unit result rows.
- `announced_lga_results` contains 225 rows and is not used in the LGA sum calculation.
- The source party code `LABO` maps to the `LABOUR` party record.

## Expected successful import report

```text
states: 37
lgas: 25
wards: 263
parties: 9
polling_units: 102
polling_unit_results: 150
announced_lga_results: 225
empty polling-unit placeholders removed: 170
polling-unit LGA IDs corrected from ward relationships: 1
location integrity: 102 of 102 imported polling units have an LGA and ward
```

## Other source tables outside the three tasks

The SQL dump also defines `agentname` (4 rows), `announced_state_results`, and `announced_ward_results`. They are not imported into this focused application because none of the three assessment tasks uses them. The `announced_state_results` and `announced_ward_results` tables have no result INSERT rows in the supplied dump. `announced_lga_results` is retained because the assessment explicitly describes it as the comparison source, but it is never used to calculate an LGA total.

The assessment does not prescribe a numeric count of polling units. The final count of 102 is derived from the supplied data after excluding only the 170 records that have no polling-unit identity or administrative identifiers.
