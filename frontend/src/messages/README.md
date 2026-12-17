# Messages

All on-screen text lives here, one file per language, with the same keys and the
same `{placeholder}` names in each.

- `en.json` - English, the source text.
- `rw.json` - Kinyarwanda. **Unreviewed draft** written by Claude (feature 21b).
  It must be checked by a native speaker before it is relied on (feature 21c),
  including the season names, tier names, crop and province names, and the
  suggested actions. The draft is not marked as such on screen.

When adding a key, add it to both files. The build fails when `rw.json` misses or adds a
key compared with `en.json`.
