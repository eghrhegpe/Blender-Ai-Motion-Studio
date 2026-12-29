# N22 · 咖啡机多件装配复制

## 从真实旧配方推导，不重造资产

Pinned `n22-native-espresso-V1.zip` contains the original 48 native transactions.
The original 43–45 duplicate three independent, already completed nodes 11/12/13
(brew head, handle, control) with the same X +320 mm displacement. Native
`duplicateObjects` accepts an ordered list. One actual transaction can append the
same nodes 14/15/16, keeping the subsequent steam wand node 17 unchanged.
The compact recipe is 46 actual transactions, not a filter on playback.

Run with the clean official 0.4.0 runtime (33470d940a1320e71ec06b82cf1d9b911e504a4d):

```sh
python workbench/arachne-course/espresso_group_transfer.py \
  --runtime /path/to/resources --out /tmp/n22-group \
  --worksheet-out /tmp/n22-worksheet
```

## Acceptance

- Both actual control and grouped authoring run via native Arachne API/CLI and
  independently reconstruct all 48 and 46 checkpoints byte-for-byte, respectively.
- Steps 0–42 are raw identical. Old 45–48 correspond to compact 43–46.
  Each pair is exactly identical in every GLB JSON field except the actual recorded
  history step list; entire BIN chunk is identical. All 18 final parts and
  2,584 triangles remain; no vertex, UV, normal, index, material or transform changes.
- Reuse `verified_duplicate` for exact existing objects, ordered sources,
  appended node IDs and attribute/offset correspondence. Wrong order,
  missing control and 310 mm instead of 320 mm are rejected against the
  actual post-operation endpoint.
- Relative transform residual is zero. The two groups' actual X-interval
  separation is 205 mm (not a universal collision or working-appliance proof).
- Historical raw checkpoint hashes match 5/49; the seven old autoBevel enum
  values (2 → 4 in current runtime) explain the difference. The in-memory
  diagnostic matches 49/49 original hashes and does not change saved or rendered evidence.
- The source-bound worksheet contains both editable archives, genuine captured
  wide/detail views and actual transaction recipe. Empty cells indicate that
  the transaction did not occur on that path. The low front-oblique profile
  uses the common native camera fit; a high angle hid the brew components behind the lid.
- Conservative grouping rejects repeated sources, incompatible offsets and
  dependence on a newly created node. Do not infer that arbitrary operations
  commute. This is a modeling experiment, not a GUI shortcut recording or
  formal course release.

No new video, model, or duplicated publication index belongs in Git.
