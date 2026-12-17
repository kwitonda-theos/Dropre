# Messages

All on-screen text lives here, one file per language, with the same keys and the
same `{placeholder}` names in each.

- `en.json` - English, the source text.
- `rw.json` - Kinyarwanda. Drafted in feature 21b, then checked by a native
  speaker, who approved the whole file with no corrections on 17 Dec 2026
  (feature 21c), including the season names.

When adding a key, add it to both files. The build fails when `rw.json` misses or adds a
key compared with `en.json`.

Any new or changed Kinyarwanda text is unreviewed until a native speaker checks it.
