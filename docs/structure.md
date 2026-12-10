## Project Structure

```
django-searchfield/
├── src/
│   └── searchfield/
│       ├── __init__.py       # Public exports
│       ├── fields.py         # SearchField, lookups registration
│       ├── normalize.py      # Normalization
│       ├── paths.py          # Dotted path resolution
│       ├── lookups.py        # word_prefix and substring
│       ├── rebuild.py        # Explicit stale checks and batch rebuild
│       ├── apps.py           # AppConfig for the management command
│       ├── management/commands/searchfield_rebuild.py
│       ├── decorators.py     # add_searchfield
│       └── errors.py         # Config, value, and path errors
├── tests/
│   ├── settings.py
│   ├── processors.py         # Importable processors used by migration tests
│   └── app/
│       └── models.py
├── docs/
├── manage.py
├── pyproject.toml
└── README.md
```

### Public API

Exported from `searchfield`:

- `SearchField`, `add_searchfield`
- `normalize_search_text`, `search_tokens`, `category_boundaries`
- `get_value_by_path`
- `rebuild_search_fields`, `is_search_stale`, `iter_stale_search_rows`
- `search_q`
- Policy constants and the `SearchFieldError` hierarchy

The field policy lives in `normalize.py`.
