## Project Purpose

**Django SearchField** stores a normalized composite of model values for ordinary ORM lookups.

### Core functionality

1. **Normalize source values** from dotted paths:
   - Format supported scalars, then split them into tokens.
   - Text uses NFKD, case folding, and Unicode categories.
   - Skip empty sources and drop duplicate rendered fragments.

2. **SearchField**:
   - A `TextField` recomputed in `pre_save` when that write includes the field.
   - Read-only (`editable=False`).
   - Not unique by default.

3. **Lookups**:
   - `word_prefix` matches the start of a token, including the first token.
   - `substring` matches inside a token.
   - Neither lookup is a database full-text engine.

4. **Decorator**:
   - `@add_searchfield()` adds fields that use the default unicode policy.

### Architecture

- **`SearchField`**: normalized composite text.
- **`add_searchfield`**: adds default `SearchField` attributes.
- **`rebuild_search_fields`**: explicit batch rebuild. Related edits are not detected.
- **`searchfield_rebuild`**: management command that discovers search fields and rebuilds them. Requires `searchfield` in `INSTALLED_APPS`.

### Use cases

- Store a predictable composite for `word_prefix` and `substring` queries.
- Allow homonyms by default.
- Rebuild stored text when the normalization policy or related source data changes.
