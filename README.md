# django-searchfield

Django `TextField` that stores a normalized composite of several source paths
for ordinary ORM lookups such as `word_prefix` and `substring`.

This is not a database full-text engine. It does not rank results, stem words,
or segment text into linguistic words. A normal B-tree index is added by
default; its performance depends on the database and the query, and it has not
been benchmarked here.

## Support

The tested compatibility matrix is Python 3.10, 3.11, and 3.12 with Django
5.0, 5.1, and 5.2. Package metadata declares the same range.

## Installation

```bash
pip install django-searchfield
```

The field works without listing the package in `INSTALLED_APPS`. Add
`searchfield` there to enable `manage.py searchfield_rebuild`.

## Quick start

```python
from django.db import models
from searchfield import SearchField


class Product(models.Model):
    name = models.CharField(max_length=100)
    code = models.IntegerField()
    created_date = models.DateField()

    search = SearchField(source_fields=["name", "code", "created_date"])
```

`Product(name="Toto (oui)-non", code=12, created_date=date(2024, 1, 2))`
stores `toto_oui_non_12_20240102`.

```python
Product.objects.filter(search__word_prefix="oui")
Product.objects.filter(search__substring="12")
```

`word_prefix="oui"` matches the token `oui`. `substring="12"` matches inside
the stored code. `word_prefix="on"` does not match the token `non`;
`substring="on"` does. The lookup section has the full matrix.

### Decorator

`add_searchfield` adds fields that use the default unicode policy. Use an
explicit `SearchField` when a model needs another policy.

```python
from searchfield import add_searchfield


@add_searchfield(search=["title", "category"])
class Article(models.Model):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=50)
```

`title="Hello"` and `category="News"` store `hello_news`. Two source values
that render identically are stored once, so `title="News"` and
`category="News"` store `news`.

## Normalization

Stored values and queries use the same pipeline.

1. Reject UTF-16 surrogate code points. They are not indexed and they are not
   treated as boundaries.
2. Normalize with NFKD, then Unicode case folding, then NFKD again.
3. Keep letters (`L*`), numbers (`N*`), and combining marks (`M*`). Marks stay
   by default because some writing systems need them. Accent-insensitive
   matching is a separate option.
4. Treat every other category as a boundary: punctuation (`P*`), separators
   (`Z*`), symbols (`S*`), and control, format, private-use, and unassigned
   characters (`C*`). The categories are read with `unicodedata.category()`.
   There is no punctuation list and no extra regular-expression package.
5. Drop empty segments, including leading, trailing, and repeated boundaries.
   Join the remaining tokens with the separator. The separator is reserved:
   each of its characters must itself be a boundary, and it must be unchanged
   by NFKD and case folding.

This is not linguistic word segmentation. Text without spaces or punctuation,
such as `東京都`, stays one token. Splitting on format characters breaks
zero-width-joiner sequences, so an emoji sequence is not preserved as a unit.
Emoji and other symbols are boundaries and are omitted. NFKD also applies
compatibility decomposition: `①` and `ﬁ` become `1` and `fi`.

| Input | Stored text |
| --- | --- |
| `Toto (oui)-non` | `toto_oui_non` |
| `O'Neil` | `o_neil` |
| `O’Neil` (U+2019) | `o_neil` |
| `Jean-Pierre` | `jean_pierre` |
| `name@example.com` | `name_example_com` |
| `12.50` | `12_50` |
| `a---b   c` | `a_b_c` |
| `été` | `e` + U+0301 + `t` + U+0301 |
| `Straße` | `strasse` |
| `東京都` | `東京都` |
| `١٢` | `١٢` |
| `hi 👍` | `hi` |

Punctuation splits emails, apostrophes, hyphens, and decimal points into
tokens. That does not validate an email address or preserve decimal or sign
semantics. `-12` and `12` both store `12`. A float's `str` form is used, so
`12.5` stores `12_5`. `Decimal("12.50")` uses fixed-point formatting and
stores `12_50`.

### Accent-insensitive option

`accent_insensitive=True` removes every combining mark after NFKD. It is
applied to both the stored value and queries. `été` and `ete` then both store
`ete`.

The option is not linguistic accent folding:

- It removes marks that are part of the writing system. `क़` stores `क़` by
  default and `क` when the option is on.
- Turkish `İ` casefolds to `i` plus a combining dot, so it differs from `i`
  unless the option is on.
- Characters that NFKD does not decompose, including `ø` and `æ`, are kept
  even when the option is on.

The policy keeps marks. Passing `accent_insensitive=True` is the explicit
opt-in for removing them.

### Boundary mode

Omitting `replace_chars` and `boundary_mode` uses category boundaries.
`replace_chars` requires `boundary_mode` `extend` or `replace`.

- `boundary_mode="unicode"`: category boundaries only. `replace_chars` must be omitted.
- `boundary_mode="extend"`: category boundaries, plus the characters in
  `replace_chars`. An empty list is valid and adds nothing. `None` is rejected,
  so an omitted list is different from an empty list.
- `boundary_mode="replace"`: only the characters in `replace_chars` are
  boundaries, plus the separator, which stays reserved. Characters outside
  that set stay in the token; they are not deleted and neighboring words are
  not merged. `replace_chars=[]` is valid: `Toto (oui)-non` stores
  `toto (oui)-non`, while a source underscore is still the separator.

`boundary_categories` replaces the default `("C", "P", "S", "Z")`. Codes may
be general (`P`) or specific (`Pd`). `None` means the default categories. An
empty tuple means no category is a boundary. In replace mode, categories and
a custom processor are rejected because they are not used.

```python
SearchField(
    source_fields=["title"],
    separator="-",
    boundary_mode="extend",
    boundary_categories=("Z",),
    replace_chars=["-"],
)
```

`Jean-Pierre Toto` stores `jean-pierre-toto` under that configuration.
With `boundary_mode="replace"` and `replace_chars=["_", " "]`, the same text
stores `jean-pierre_toto`: the hyphen remains inside the first token.

### Boundary processor

`boundary_processor` replaces category splitting. It is a module-level
function, or a dotted path to one, with this contract:

- Input: the prepared string (NFKD, casefold, and mark removal when enabled).
  Surrogates have already been rejected.
- Output: a `list[str]` of segments. Empty segments are dropped.
- Failures: exceptions propagate. A return value that is not a list of
  strings raises `SearchFieldError`.
- The separator is reserved. If a segment still contains it, that segment is
  split on the separator before tokens are joined.
- The callable must be importable from its dotted path. Lambdas and nested
  functions are rejected so migrations can be reconstructed.
- In replace mode the processor is not called and must not be set.

`searchfield.normalize.category_boundaries` is the default processor.

## Lookups

Both lookups normalize the query with the field's policy. Query text is not
formatted as a source value: the query `"True"` does not become the stored
boolean token `1`. Search for `1` or `0`.

Multiple tokens are combined with AND. Token order does not matter.
`non only` matches a value stored from `only non`. A query that normalizes to
no tokens, including `""` and `---`, matches nothing.

The stored value has no leading separator. `word_prefix` still matches the
first token, because it uses a prefix match on the whole value as well as a
match after the separator. It does not match inside a token.

| Stored text | Lookup | Query | Match |
| --- | --- | --- | --- |
| `non` | `word_prefix` | `on` | no |
| `only` | `word_prefix` | `on` | yes |
| `xx_only` | `word_prefix` | `on` | yes |
| `non` | `substring` | `on` | yes |
| `toto_oui_non` | `word_prefix` | `non only` | no (`only` is absent) |
| `only_non` | `word_prefix` | `non only` | yes |

```python
from django.db.models import Q

from searchfield import search_q

Record.objects.filter(search__word_prefix="on")
Record.objects.filter(search__substring="on")
Record.objects.filter(search_q("search", "on") & Q(active=True))
Record.objects.filter(search_q("search", "on", lookup="substring"))
```

`search_q` returns a `Q` object for one `SearchField`. It uses the same SQL
lookups, so the query text is normalized with that field's options when the
database compiles the filter. `lookup` is `word_prefix` by default.

`東京都` is one token. `word_prefix="東京"` matches it. `word_prefix="京都"`
does not. `substring="京都"` does.

A custom processor that leaves a hyphen inside a token makes that hyphen part
of the word. For stored `a_b-c`, `word_prefix="b"` matches because `b-c`
starts with `b`, and `word_prefix="c"` does not.

## Source values

Empty `None` and `""` are skipped. A source that normalizes to no tokens is
skipped. When every source is skipped, the field stores `NULL`.

The unicode policy accepts:

| Type | Stored literal before tokenizing |
| --- | --- |
| `bool` | `1` or `0` |
| `int` | `str(value)`; a leading minus is a boundary |
| `float` | `str(value)`; the decimal point is a boundary |
| `Decimal` | fixed-point format; the decimal point is a boundary |
| `date` | `YYYYMMDD` |
| `datetime` | `YYYYMMDD`; the time is not stored |
| `time` | `HHMMSS`; microseconds are not stored |
| `UUID` | canonical text; hyphens are boundaries |
| `str` | the unicode policy |

Any other type raises `SearchFieldValueError`, including `bytes`, mappings,
and sequences. Point paths at scalars. `0` and `False` are kept. Under the
unicode policy both render as `0`, so they collapse to one fragment when
duplicate removal runs. Duplicate removal compares rendered source fragments
and keeps the first source order. It does not collapse repeated tokens inside
one source: `A B` and `A` store `a_b_a`.

## Paths

`get_value_by_path()` reads dotted paths.

Missing data returns the default (`None` unless another default is passed):

- empty path
- `None` anywhere in the chain, including a null relation
- missing attribute
- missing mapping key
- sequence index past the end
- `AttributeError` raised by a property

Other exceptions raised by a property propagate. Indexing a value that does
not support indexing raises `PathResolutionError`. Numeric segments index
sequences, including strings, when the current value is not a mapping and has
no attribute of that name. A digit key on a mapping looks up that string key.

```python
search = SearchField(
    source_fields=[
        "name",
        "contact.lastname",
        "payload.firstname",
        "items.0",
    ]
)
```

## Freshness

`pre_save` computes the value when Django includes the field in a write, and
it assigns that value on the instance.

| Operation | Search value |
| --- | --- |
| `Model.save()` and `QuerySet.create()` | Recomputed |
| `save(update_fields=[...])` when this field is listed | Recomputed |
| `save(update_fields=[...])` when this field is omitted | Left unchanged |
| `QuerySet.update()` | Left unchanged |
| `bulk_update()` | Left unchanged; listed fields are written as they are |
| `bulk_create()` | Recomputed, because Django's INSERT compiler calls `pre_save` |
| `update_or_create()` on an existing row | Recomputed, because Django includes fields that override `pre_save` |
| Saving a related object | Left unchanged |

There is no signal that walks reverse relations. After `contact.lastname`
changes, rebuild the dependents yourself:

```python
from searchfield import is_search_stale, rebuild_search_fields

stale = is_search_stale(record, "search")
written = rebuild_search_fields(
    Record.objects.filter(contact=contact),
    batch_size=500,
)
```

`rebuild_search_fields` orders by primary key, computes every `SearchField`
on the model (or `field_names`), and writes batches with `bulk_update` through
the model's unfiltered base manager. A filtered default manager does not drop
rows that the queryset included, and the return value is the number of rows
the database update reports. Rows that were already current are still written
unless `only_changed=True`. `save()` is not called. Pass `select_related` on
the queryset when the paths
read relations. The queryset must not be sliced.

`is_search_stale` and `iter_stale_search_rows` compare values in Python.
They are not a database-side checksum.

The rebuild is deterministic. Running it again after a crash rewrites each
selected row. To skip rows already written, pass `pk_gt` with the last
primary key known to have been committed. Do not call the helper from a
historical data migration: that migration would import today's models, and
those models can change after the migration is written. Run it from a deploy
step. With `searchfield` in `INSTALLED_APPS`, the project command discovers
every concrete model:

```bash
python manage.py searchfield_rebuild
python manage.py searchfield_rebuild app_label.Record
python manage.py searchfield_rebuild app_label.PolicyText.extended app_label.PolicyText.replaced
python manage.py searchfield_rebuild app_label.Record --batch-size 500 --pk-gt 1000
```

A model can have several search fields. The command computes the selected
fields of each model together and writes them in one `bulk_update` per
batch. It reads through the unfiltered base manager, so a filtered default
manager does not hide rows, and it follows forward relations named by the
source paths. Rows that already store the computed value are skipped.
`--force` writes them again. `--pk-gt` resumes one model after the last
primary key known to have been written. Proxy models are skipped; rebuild
the concrete model. The command uses the current application code, so it
does not belong in a historical data migration.

## Upgrading from 0.1

0.2 removes the 0.1 pipeline. There is no compatibility mode. `normalization`
and `make_searchable` are gone. A field or a migration that passes
`replace_chars` without `boundary_mode` does not load.

1. Upgrade the package and the application together.
2. Remove `normalization` from fields and from migrations that still carry it.
3. Give `replace_chars` a `boundary_mode` of `extend` or `replace`, or remove
   `replace_chars` and use category boundaries.
4. Rebuild stored rows with `searchfield_rebuild` before expecting queries to
   match. `True` and `False` store `1` and `0`. Marks are kept unless
   `accent_insensitive=True`.
5. If the rebuild stops, run it again. Use `pk_gt` only to skip rows already
   written.

## Configuration reference

`SearchField` is a `TextField`. Defaults:

- `editable=False` (forced)
- `blank=True`, `null=True`
- `db_index=True`
- `unique=False`
- `separator="_"`
- `boundary_categories=("C", "P", "S", "Z")`
- `accent_insensitive=False`

`unique=True` is passed through to Django. It was not verified on backends
that limit indexed text length. `max_length` is accepted by `TextField` but
the database column is still text.

Invalid options raise `SearchFieldConfigError` when the field is constructed,
not while a migration is later loaded. Processor paths and category tuples
are included in `deconstruct()` when they differ from the defaults, so
migrations can rebuild the field.

## Development

```bash
python -m pip install -e ".[dev]"
python manage.py check
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m mypy src
```

CI runs that test suite on the Python and Django matrix above and fails if
`tests/test*.py` is absent. It also builds the package and installs the wheel
in a clean environment.

## License

MIT
