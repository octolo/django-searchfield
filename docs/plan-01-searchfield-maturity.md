# Plan 01: Preparing django-searchfield for Reusable Search

## Status and objective

`django-searchfield` provides a Django field that stores normalized values
from multiple source paths. It is currently classified as beta. This plan
identifies the work needed for a predictable, tested, reusable library.

The library must remain independent of consumer applications, their models,
their request parameters, and their domain-specific search policies.

## Current behavior and limitations

- `SearchField` combines source values, resolves dotted paths, and normalizes
  accents and case. It removes duplicate formatted source values and joins
  them with a separator.
- By default, `_`, `;`, and `,` are replaced with spaces before normalization.
  Other punctuation is removed, not treated as a word boundary. For example,
  `Toto (oui)-non` becomes `toto_ouinon`. Configuring `replace_chars` to
  include `(`, `)`, and `-` produces `toto_oui_non`.
- Stored values have no leading separator. A consumer that searches for
  `_word` will not match a word at the start of the field without additional
  query handling.
- `pre_save` derives the value during a normal model save. Queryset updates,
  partial saves that exclude the search field, and updates to related objects
  do not automatically refresh every affected stored value.
- The boolean formatting branch is unreachable because `bool` is also an
  `int`: `True` and `False` currently become `true` and `false`, rather than
  the intended `1` and `0`.
- The repository has example models but no automated test suite. CI currently
  warns when tests are absent rather than failing.
- The documentation calls this full-text search, but the library stores
  normalized text for ordinary ORM lookups; it does not itself implement a
  database full-text search engine.

## Numbered implementation plan

### 01. Establish a tested baseline

Add characterization tests for the existing public APIs: `SearchField`,
`make_searchable`, path resolution, and `add_searchfield`. Exercise actual
model persistence and retrieval, migration serialization, configuration,
empty values, duplicates, Unicode, dates, numbers, and booleans. Distinguish
existing behavior from desired behavior before changing it.

Make CI fail if the expected tests are absent. Align the tested Python and
Django versions with the support policy and package metadata.

**Acceptance criteria**

- Tests run against the declared compatibility matrix and fail on regressions.
- Current behavior is captured before intentional changes are introduced.
- Packaging and installation are checked in a clean environment.

### 02. Define normalization and word-boundary semantics

Adopt a documented, versioned normalization policy based on Unicode
character categories rather than a finite list of punctuation characters.
The following is a proposed new policy, not the current implementation:

1. Normalize Unicode text with NFKD and apply Unicode case folding. Apply
   the same pipeline to source values and queries.
2. Keep letters (`L*`), numbers (`N*`), and combining marks (`M*`) in
   tokens. Do not remove marks by default: they can be essential to writing
   systems, not merely accents. If accent-insensitive matching is offered,
   define it as an explicit, tested option with documented limitations.
3. Use the Python standard library's `unicodedata.category()` for default
   splitting, with no hand-maintained punctuation list or additional regex
   dependency. Treat punctuation (`P*`), separators (`Z*`), symbols (`S*`),
   and control, format, private-use, and unassigned characters (`C*`) as
   token boundaries. This includes underscores, apostrophes, hyphens,
   parentheses, slashes, spaces, tabs, newlines, nonbreaking spaces,
   zero-width format characters, and emoji. Reject invalid surrogate code
   points explicitly instead of silently indexing them.
4. Collapse adjacent boundaries and omit leading and trailing boundaries.
   Join nonempty tokens using the configured separator. Validate the
   separator so it cannot be confused with token content or collide with the
   normalization policy.
5. Normalize each query into tokens using the same options. Define and test
   word-prefix and substring lookups separately: word-prefix matching must
   match the start of the field as well as words after a boundary, and must
   not match inside a word. Explicitly define how multiple query tokens are
   combined and whether ordering matters; do not infer those semantics from
   normalization alone.

This policy is not linguistic word segmentation. In particular, scripts
without spaces are not automatically divided into words, and splitting
zero-width joiners can alter emoji or script sequences. Document these
limitations and make any alternative language-specific behavior an explicit
policy rather than an implicit promise.

With the proposed policy, punctuation separates the components of an email,
apostrophized name, hyphenated word, or decimal number. A multi-token search
can use those components, but matching an exact email or preserving decimal
semantics requires a separate, explicitly defined lookup. Normalization alone
must not claim to validate email addresses or numbers.

Provide a configurable boundary processor. Its default implementation uses
`unicodedata.category()` with a configurable set of Unicode categories. Allow
consumers to provide another deterministic processor when category-based
splitting is insufficient. Define the processor's input, output, error
behavior, and migration serialization contract before exposing it as public
API. Invalid configuration and processor failures must surface explicitly.

Combine the processor with `replace_chars` using an explicit mode:

- **Extend:** add explicitly configured characters to the boundaries
  identified by the processor.
- **Replace:** use an explicitly configured set of boundary characters
  instead of the processor's boundaries. Define how characters outside that
  set are normalized; do not silently discard them or merge neighboring words.

Expose the mode explicitly and distinguish an empty configured set from an
omitted setting. Keep existing `replace_chars` consumers compatible through
a documented legacy mode or a versioned upgrade, including a rebuild of
existing stored values. Avoid silently switching existing consumers to
accent-sensitive matching. Apply the same processor, mode, and configuration
to both stored values and queries. Custom processors must be importable and
migration-serializable; reject unsupported configurations rather than
producing migrations that cannot be reconstructed.

**Acceptance criteria**

- Test `Toto (oui)-non`, `O'Neil`, curly apostrophes, `Jean-Pierre`,
  `name@example.com`, `12.50`, and repeated or adjacent boundaries.
- Cover representative Unicode categories, including nonbreaking spaces,
  dashes, punctuation from different scripts, emoji, format characters,
  combining marks, non-Latin letters, and non-ASCII digits.
- Verify composed and decomposed Unicode forms, case folding, empty and
  boundary-only input, custom separators, and invalid surrogate input.
- Test extending and replacing defaults, including an empty replacement set,
  configuration serialization, and existing `replace_chars` behavior.
- Test default and customized Unicode categories, a custom processor,
  processor errors, migration round-trips, and consistent query processing.
- Verify normalization is deterministic and idempotent, including with
  generated Unicode inputs. Check category rules across supported code points
  for the Unicode version used by each supported Python runtime.
- Verify first and later word-prefix matches, multi-token behavior, and
  substring behavior through database lookups, including negative cases such
  as `on` not matching the start of `non`.
- Verify that the selected policy preserves required marks in non-Latin text
  and that documented accent-insensitive options behave consistently for
  indexing and queries.

### 03. Make formatting and path resolution predictable

Define supported source value types and their exact representation. Correct
boolean formatting only with an explicit compatibility decision. Document
missing attributes, null relations, dictionary keys, list indices, properties,
and failures while resolving paths. Avoid silently treating programming errors
as missing data unless that behavior is explicitly part of the API.

**Acceptance criteria**

- Focused tests cover supported values, missing paths, and resolution errors.
- Formatting and failure behavior are documented and consistent with tests.

### 04. Specify the freshness contract

Document which operations refresh stored search values, including normal
saves, partial saves, queryset updates, bulk operations, and changes to
related objects. Decide whether to provide generic refresh or rebuild tools;
do not imply automatic synchronization where it is not implemented.

**Acceptance criteria**

- Persistence tests demonstrate the supported and unsupported update paths.
- Consumers have documented, executable guidance for rebuilding stored values
  and handling dependent records when source data changes.

### 05. Preserve compatibility and support safe upgrades

Changes to normalization, separators, or formatting affect both stored data
and queries. Define a versioning and deprecation policy before changing
defaults. Describe how consumers can detect stale values, rebuild them in
batches, coordinate deployment of query changes, and recover from an
interrupted rebuild.

Test migration serialization and reconstruction for default and non-default
field options. Avoid importing mutable application models into historical data
migrations; document the limits of any proposed rebuild approach.

**Acceptance criteria**

- Existing consumers have a documented upgrade path, including reindexing.
- Migration round-trip tests preserve supported field configuration.
- Changes to stored output are explicit, tested, and recorded in release notes.

### 06. Complete the public documentation

Document the public API, configuration examples, actual field type, search
lookup patterns, limitations, supported versions, and freshness guarantees.
Describe this feature as normalized composite text search rather than a
full-text search engine. Include examples for word-prefix and substring
queries, clearly distinguishing their results.

**Acceptance criteria**

- Examples match executable tests and the implementation.
- Documentation does not promise automatic updates or backend-specific
  performance that has not been verified.

## Out of scope

- Application-specific models, permissions, tenant policies, or UI behavior.
- Automatic adoption by a particular consumer.
- Database-specific full-text ranking, linguistic stemming, or search
  relevance unless separately specified and tested.
