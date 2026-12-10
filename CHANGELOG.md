# Changelog

## 0.2.0

The 0.1 pipeline is removed. Stored values and queries use one policy:
NFKD, case folding, and Unicode category boundaries. Combining marks stay.
Rebuild stored rows before expecting old data to match. There is no
compatibility mode.

- Normalization: NFKD, case folding, and category boundaries (`C*`, `P*`,
  `S*`, `Z*`). Letters, numbers, and marks stay in tokens. Surrogate code
  points raise `SearchFieldError`.
- `accent_insensitive=True` removes combining marks for both indexing and
  queries. It also removes marks used by non-Latin writing systems.
- `boundary_mode` is `unicode`, `extend`, or `replace`. `replace_chars`
  requires `extend` or `replace`. An empty `replace_chars` list keeps every
  character except the reserved separator. An empty `boundary_categories`
  tuple selects no category. `None` still means the default categories.
- `normalization` and `make_searchable` are removed. A migration that still
  passes them does not load.
- Custom boundary processors must be importable module-level functions and
  are stored in migrations as dotted paths.
- Boolean source values store `1` and `0`. `bool` is checked before `int`.
- Lookups `word_prefix` and `substring` normalize queries with the field
  policy. Multiple tokens are required together and their order does not
  matter. An empty token list matches nothing. `word_prefix` matches the
  first token even though the stored value has no leading separator, and it
  does not match inside a token. `search_q` returns a reusable `Q` for either
  lookup.
- Unsupported source types raise `SearchFieldValueError`.
- Path resolution returns the default for missing data and raises
  `PathResolutionError` when a numeric segment indexes a value that cannot
  be indexed. Other property exceptions propagate.
- `rebuild_search_fields`, `is_search_stale`, and `iter_stale_search_rows`
  recompute stored values explicitly. The rebuild writes through the
  unfiltered base manager and returns the number of rows the database
  reports. `only_changed=True` skips rows that already match.
  Related saves, `QuerySet.update`, `save(update_fields=...)` that
  omits the search field, and `bulk_update` do not recompute it. `save()`,
  `bulk_create()`, and `update_or_create()` do, because those paths call
  `pre_save`.
- `manage.py searchfield_rebuild` discovers concrete models and their search
  fields. Add `searchfield` to `INSTALLED_APPS` to use it. Several fields
  on one model are written together. Unchanged rows are skipped unless
  `--force` is set.
- The field is documented as a `TextField` of normalized composite text, not
  as a full-text search engine.

## 0.1.1

Initial beta field: dotted source paths, legacy normalization, and the
`add_searchfield` decorator.
