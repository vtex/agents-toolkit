<!--
Sync Impact Report
- Version change: 2.0.0 → 3.0.0 (MAJOR)
- Reason for MAJOR: the root engineering constitution redefines Specification Traceability —
  a product spec is no longer mandatory; an engineering spec may originate in engineering and
  then MUST open with an "Origin Without Product Spec" section. XIV is redefined accordingly,
  and XV is narrowed to specs derived from a product spec. Root prevails over the previous rule.
- Modified principles:
  - I. Python Code Quality and Explicitness: adds root "Code Clarity and Language" — code,
    identifiers, comments, and technical documentation MUST be in English
  - III. Testing with pytest (NON-NEGOTIABLE): adds backend refusal paths — rejected calls
    (401/403/cross-project) MUST surface a typed error and leave execution state unchanged;
    hermeticity rule now defers to XX
  - VIII. Never Trust External Input: adds the backend ban on interpolating unvalidated input
    into paths, URLs, queries, or templates, and inbound-callback verification
  - IX. Fail Gracefully and Predictably: adds backend atomicity — multi-step operations MUST
    NOT record effects before the external call succeeds
  - XI. Stateless Execution and Peak Load: adds backend bounded collections, no N+1 request
    loops, no subprocesses inside executions, scope-keyed caches with TTL
  - XII. Observability and Diagnosable Errors: adds root rule — errors MUST NOT be silently
    swallowed
  - XIV. Specification Traceability: redefined (two paths: derived from product spec, or
    originating in engineering)
  - XV. No Silent Divergence: applies only to specs derived from a product spec
  - XVI. Version Control and Review: adds root PR size limit (< 2,000 changed lines, excluding
    machine-generated artifacts such as `poetry.lock`)
  - XVII. Contained Changes: provenance corrected to the root constitution (text unchanged)
- Added principles:
  - XIX. Proportional Design (root)
  - XX. Verification Integrity (root)
  - XXI. Explicit, Scoped Authorization (backend)
  - XXII. Backward-Compatible Data Evolution (backend)
- Added sections: none (Quality Gates and Development Workflow updated)
- Removed sections: none
- Templates requiring updates:
  - ⚠ .specify/templates/spec-template.md: lacks both mandatory opening sections ("Inheritance
    from Product Spec" / "Origin Without Product Spec", XIV) and a peak-load declaration (XI);
    not edited by this run
  - ⚠ .specify/extensions/git/git-config.yml: auto-commit messages use "[Spec Kit] ..." which
    violates XVIII; not edited by this run
  - ✅ .specify/templates/plan-template.md: Constitution Check gates resolved at runtime
  - ✅ .specify/templates/tasks-template.md: test tasks per story already supported
- Follow-up TODOs:
  - TODO(BRANCH_PROTECTION): confirm GitHub branch protection on `main` requires one approval
    and a green CI run and blocks direct pushes (XVI); could not be verified locally
  - TODO(COVERAGE_GATE): `.github/workflows/ci.yml` does not enforce the 95% floor
    (no `--cov-fail-under=95`) (III)
  - TODO(DEPENDENCY_AUDIT): no dependency vulnerability check runs in CI (XIII)
  - TODO(HTTP_TIMEOUTS): `weni/flows/client.py` (`_send`), `weni/vtex/client.py`, and
    `weni/broadcasts/sender.py` call `requests` without `timeout=` (IX)
  - TODO(RETRY_POLICY): no bounded retry exists for Flows or Retail calls; broadcast `POST`
    needs a deduplication key before it can be retried (X)
  - TODO(TRACE_REDACTION): `weni/tracing/tracer.py` `_serialize_value` serializes public
    attributes of any object, so a traced method receiving `Context` records `credentials`,
    `project['auth_token']`, and contact PII (XII, XIII)
  - TODO(ERROR_PII): `FlowsHTTPError` and `VtexHTTPError` embed the raw response body (may
    contain contact names, URNs, order customer data) in their messages (XII)
  - TODO(ERROR_IDENTIFIERS): `Context` defines no account or correlation identifier; decide
    their source before XII can be fully met
  - TODO(SILENT_EXCEPT): `weni/tracing/tracer.py` has four `except Exception: pass` blocks
    (serialization fallbacks and duration calculation) that discard failures without
    narrowing the exception or recording it (XII)
  - TODO(CHANGELOG_FORMAT): CHANGELOG.md entries since 2.3.2 are flat lists without Keep a
    Changelog categories, and the 2.10.1 heading carries a malformed date (`2-26-11-06`);
    new entries MUST comply (VII)
  - TODO(SPEC_ORIGIN): `specs/001-flows-client`, `specs/002-flows-contacts`, and
    `specs/003-vtex-proxy` open with neither the inheritance nor the origin section; decide
    backfill with "Origin Without Product Spec" or grandfathering (XIV). Their verbatim
    `Input` quotes in Portuguese predate I; new specs MUST record input in English

Provenance:
- Source: weni-ai/vtex-cx-engineering-constitutions (main), fetched 2026-12-16
- Files: base-constitution.md, backend/base-constitution.md
- Domains: backend
- Project layer: previous .specify/memory/constitution.md v2.0.0, pyproject.toml,
  .github/workflows/, README.md, CHANGELOG.md, specs/, weni/
-->

# Weni Agents Toolkit Constitution

## Core Principles

### I. Python Code Quality and Explicitness

Code MUST be clear, small, and purposeful. Functions and classes MUST have a single
responsibility and descriptive names. Public APIs (anything importable from `weni` or its
subpackages) MUST have docstrings describing purpose, parameters, and return values.
Dead code and commented-out blocks MUST NOT be merged.

All code, identifiers, comments, docstrings, and technical documentation (README, `docs/`,
`specs/`, CHANGELOG) MUST be written in English; domain-specific terms or acronyms that only
carry meaning in their original language MAY remain untranslated.

What a piece of code does MUST be evident where it happens: clarity takes priority over
brevity or cleverness, and hidden side effects and implicit control flow MUST NOT be
introduced to save lines. Any literal that carries meaning — a URL, a path, a threshold, a
limit, a timeout, a retry count — MUST be a named constant (as `FlowsClient.DEFAULT_FLOWS_URL`
and `VtexSender.PROXY_PATH` are) rather than an inline value; a literal with no meaning beyond
its own value, such as an index of 0 or an increment of 1, is exempt. Comments MUST explain
why a decision was made — the constraint, the trade-off, or the external quirk — and MUST NOT
restate what the code says; code that needs a comment to explain what it does SHOULD be
rewritten to say it directly.

Line length is 119 characters and formatting follows the `ruff format` configuration in
`pyproject.toml` (single quotes, tab indentation). Compatibility with Python >= 3.10 MUST be
preserved; syntax beyond 3.10 MUST NOT be used.

**Rationale**: this is a published PyPI library (`weni-agents-toolkit`) whose public surface
is consumed by external agents, and it is read far more often than written, usually by
someone without the original context. A shared language lets any engineer across teams review
it, an unexplained literal is a decision nobody can review, and clarity and stability outweigh
cleverness.

### II. Static Typing with mypy (NON-NEGOTIABLE)

All new and modified code MUST carry complete type annotations on function signatures,
class attributes, and return types. `poetry run mypy weni` MUST pass with zero errors before
merge. `# type: ignore` MUST be used only as a last resort, MUST be scoped to a specific
error code (e.g. `# type: ignore[arg-type]`), and MUST include an adjacent comment
explaining why it is unavoidable (see XX). `Any` MUST NOT be introduced in public signatures
when a precise type (including `typing-extensions` constructs) is expressible.

**Rationale**: the toolkit advertises type-safe components; typing is part of the product
contract, not an internal convenience.

### III. Testing with pytest (NON-NEGOTIABLE)

Every behavior change MUST be covered by pytest tests colocated in the module's `tests/`
directory (e.g. `weni/broadcasts/tests/`), following the existing layout. Tests MUST be
written for new features, bug fixes (regression test reproducing the bug first), and
contract changes.

Every flow — a use case reachable from the public API, such as a `Tool` execution that reads
and updates a contact through `Contact` → `ContactSender` → `FlowsClient`, or fetches an order
through `self.vtex` → `VtexSender` → `RetailClient` — MUST have at least one test covering it
through its real entry point (a real `Tool` with a real `Context`, as
`weni/broadcasts/tests/test_integration.py` does) from input to resulting effect: the outbound
request built and the value returned or error raised, mocking only at the HTTP boundary. Every
flow MUST cover its success path and its failure paths (invalid input, HTTP error, network
failure); an error path that no test exercises MUST NOT be considered covered. Whenever the
called API restricts the operation by credentials or project scope, flow tests MUST also cover
refusal paths: a 401/403 response MUST surface as the integration's typed error and MUST leave
execution state unchanged — no event recorded, no `messages_sent` entry, no in-place
`context.contact` refresh. Tests that assert a single method in isolation SHOULD be used for
edge cases and input variations, but MUST NOT be the only coverage a flow has.

`poetry run pytest` MUST pass before merge. Total test coverage (measured with `pytest-cov`
over `weni`) MUST be at least 95% and MUST NOT decrease relative to the base branch; a PR that
drops coverage below 95% MUST NOT be merged until tests restore the floor. External services
(HTTP, Lambda, platform APIs) MUST be stubbed with `pytest-mock` at the boundary as XX
requires.

**Rationale**: the library runs inside user-facing conversational agents, so regressions reach
production conversations directly. A suite made only of isolated method tests can be green
while the composition is broken, and failure and refusal paths are the least exercised in
development and the most expensive in production.

### IV. Linting with ruff

`poetry run ruff check .` MUST pass with zero violations before merge. Lint rules are
configured centrally in `pyproject.toml`; per-file or inline suppressions (`# noqa`) MUST
be justified with a comment and scoped to a specific rule (see XX). Lint configuration
changes MUST be proposed in a dedicated PR, not bundled with feature work (see XVII).

**Rationale**: a single enforced lint baseline keeps the codebase uniform across
contributors and removes style debates from code review.

### V. Consistency with the `weni` Package Structure

New functionality MUST follow the established package layout: one subpackage per domain
under `weni/` (e.g. `broadcasts/`, `components/`, `contacts/`, `context/`, `events/`,
`flows/`, `responses/`, `vtex/`), each with its own `__init__.py` exposing the public API and
a `tests/` directory. New domains MUST be introduced as new subpackages, not as loose modules
at the root. Existing patterns — `Tool`/`Skill` execution via `Context`, typed response
classes, component-based messages, the facade → sender → client split — MUST be reused and
extended rather than duplicated or bypassed. New integrations with the Flows platform MUST
issue their requests through `weni.flows.FlowsClient`, and new VTEX calls through
`weni.vtex` (`VtexSender` / `RetailClient`), so that timeouts, retries, and error translation
(IX, X) live in one place per service.

**Rationale**: consumers rely on predictable import paths and idioms; structural drift
multiplies maintenance cost and breaks downstream agents.

### VI. Versioned Public Contracts

The public contract of this library is everything importable from `weni` and its
subpackages, plus the shape of the results it hands to the Weni platform (responses,
components, events, and traces). Any change to it MUST be versioned following SemVer through
the `version` field in `pyproject.toml`: MAJOR for breaking changes, MINOR for
backward-compatible additions, PATCH for fixes. Changes MUST be backward compatible or ship
with an announced deprecation path: the old API keeps working, emits a `DeprecationWarning`
naming its replacement (via `typing_extensions.deprecated`, as in `weni/events/event.py`), is
listed under `Deprecated` in `CHANGELOG.md`, and is removed only in a later MAJOR. Silent
breaking changes MUST NOT be introduced; every breaking change MUST be justified in its PR and
engineering spec.

**Rationale**: agents built on the toolkit pin it from PyPI and depend on stable contracts;
explicit versioning and deprecation give them a predictable path to adapt without broken
conversations in production.

### VII. Changelog Maintenance

`CHANGELOG.md` MUST follow the Keep a Changelog format. Every user-facing change MUST appear
under its release heading (`## [X.Y.Z] - YYYY-MM-DD`) in the appropriate category: `Added`,
`Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`. The release heading MUST match the
`pyproject.toml` version and the git tag that triggers `.github/workflows/cd.yml` to publish
to PyPI. Entries SHOULD describe the impact for consumers rather than repeat commit subjects.
When the public API changes, the relevant README or `docs/` pages MUST be updated in the same
change.

**Rationale**: the changelog is the release documentation PyPI consumers read before
upgrading; SemVer alignment between changelog, `pyproject.toml`, and tag keeps upgrade
expectations predictable.

### VIII. Never Trust External Input

Everything that reaches toolkit code from outside it MUST be treated as potentially
malicious, incomplete, or incorrect until validated: tool parameters (often filled by an LLM
from conversation text), contact, project, and globals data in `Context`, and payloads
returned by platform or third-party APIs. Every such input MUST be validated for type,
format, range, and business rules where it enters toolkit code, before it is used to build a
request or a response, failing with a typed error before any outbound call (as
`weni.contacts` does for an empty payload or `urns` in the body).

External input MUST NOT be interpolated directly into request paths, URLs, query strings,
headers, or message templates: it MUST be validated and encoded first, as
`VtexSender.order_path` rejects path, query, and whitespace characters and quotes the order
id, and `VtexSender.normalize_path` rejects absolute URLs so a caller cannot redirect a
request to another host. Base URLs MUST come only from configuration (`Context` or
environment), never from tool parameters. If the toolkit ever accepts inbound callbacks or
tokens, they MUST be verified for authenticity, expiry, and replay before any side effect,
using server-fixed algorithms and constant-time comparison (`hmac.compare_digest`).

Authorization belongs to the APIs the toolkit calls: every outbound request MUST carry the
project's credentials, and a local check MUST NOT be used to replace or skip server-side
authorization (see XXI).

**Rationale**: conversation content is user-controlled and can be crafted to inject values
into Flows or Retail requests, traverse to unintended VTEX endpoints, or corrupt contact
records. Validating and encoding at entry stops that before it leaves the process, while
server-side authorization remains the only check that cannot be bypassed.

### IX. Fail Gracefully and Predictably

Every outbound network call made by toolkit code MUST set an explicit timeout defined as a
named constant and MUST NOT block indefinitely; a `requests` call without `timeout=` MUST NOT
be merged. Failures MUST be handled explicitly and surfaced through the integration's typed
error hierarchy (e.g. `FlowsClientError` and its subclasses `FlowsClientConfigError`,
`FlowsHTTPError`, `FlowsNetworkError`, `FlowsResponseError`; `VtexError` and its subclasses)
— never as an unhandled `requests` exception, a bare `Exception`, or a message that leaks
tokens, headers, or internal details.

Multi-step operations that must succeed or fail together MUST NOT leave execution state or
external systems partially updated: effects recorded in the execution — events, operation
logs such as `contacts_updated` or `messages_sent`, the in-place `context.contact` refresh —
MUST be recorded only after the external call they describe succeeds, and a later external
side effect MUST NOT be triggered when an earlier step it depends on failed.

**Rationale**: tools run inside a time-bounded Lambda execution in the middle of a live
conversation; one hanging dependency consumes the whole budget and the user gets no answer.
Typed, predictable errors let the agent decide how to recover instead of crashing, and
recording effects only after success keeps what the agent believes in line with what actually
happened.

### X. Bounded Retry Over REST

When toolkit code propagates data to another service over REST (e.g. sending a broadcast,
updating a Flows contact, or writing through the VTEX proxy), a failed call MUST be retried
rather than dropped. A retry MUST be attempted only for failures that could succeed on another
attempt — a connection error, a request timeout, an HTTP 5xx, or an HTTP 429 — and MUST NOT be
attempted on a 4xx that reflects a defect in the request itself. A retry MUST only be applied
to an operation that is idempotent (by HTTP semantics or because it sets absolute values, as a
contact field update does) or protected by a deduplication key; a non-idempotent operation
such as a broadcast `POST` MUST be made idempotent rather than left without retry. Every retry
policy MUST define a maximum number of attempts and a backoff strategy as named constants;
unbounded retry MUST NOT be used, and the worst-case total duration SHOULD fit inside the
tool's execution budget. When attempts are exhausted, the failure MUST be logged and MUST
reach the caller as a typed error so the agent can recover; it MUST NOT be silently discarded.

**Rationale**: propagation between services fails for transient reasons far more often than
permanent ones, so retrying keeps Flows and the agent consistent. Retrying a rejected request
or a non-idempotent operation multiplies load or duplicates effects, unbounded retry amplifies
an outage, and an exhausted retry that is swallowed makes data disappear between two systems
that each believe they succeeded.

### XI. Stateless Execution and Peak Load

Toolkit code MUST be stateless across executions so that the host runtime can scale
horizontally. The Lambda process is reused between warm starts, so state that outlives a
single tool, rule, or preprocessor execution MUST NOT be kept in module globals, class
attributes, or local disk (`/tmp`); it MUST live in an external store shared by all instances
(for example, Flows contact fields). Per-execution state — events, traces, messages sent —
MUST be scoped to the execution instance, as `Tool` already does for events. Every engineering
spec MUST declare the peak load its feature is expected to sustain, stated as peak and not as
average — for this library, the peak rate of executions and of outbound requests the feature
drives against platform APIs such as Flows and Retail.

Operations that return collections (e.g. order searches, contact listings) MUST be bounded
through pagination or an explicit cap defined as a named constant. Toolkit code MUST NOT issue
one outbound request per item in a loop when the target API offers a batch or filtered
endpoint (N+1), and MUST NOT spawn OS processes during an execution. Any cache of scoped data
MUST key on the project identifier (and contact identifier when contact-specific), define an
explicit TTL, and be invalidated by every toolkit write path that mutates the cached data.

**Rationale**: state leaked between warm starts mixes data across conversations and makes
scaling out unsafe. Sizing for average traffic guarantees failure during sales peaks, and a
declared peak turns capacity into a number that can be reviewed and tested. Bounded
collections, batched requests, and scope-keyed caches keep each execution within its time
budget and stop one project's data from being served to another.

### XII. Observability and Diagnosable Errors

Logs emitted by toolkit code MUST be structured. Logs, execution traces (`weni.tracing`),
events, and exception messages MUST NOT contain secrets — `context.credentials`,
`context.project['auth_token']`, Authorization headers — or sensitive personal data: contact
names, URNs (they embed phone numbers), e-mail addresses, government identifiers, or customer
data returned by VTEX. Errors MUST be traceable across components through a correlation
identifier. Errors MUST NOT be silently swallowed: a caught exception MUST either be handled
explicitly as expected control flow — catching the narrowest exception type that the fallback
covers — or recorded with structured context; `except Exception: pass` MUST NOT be merged.

Every error report the toolkit produces — the `error`/`error_summary` of an execution trace
and the typed exceptions it surfaces to the host runtime, which forwards them to error
tracking — MUST carry enough context to be located and filtered without reproducing it: at
minimum the project identifier (`context.project['uuid']`), the account identifier, the user
identifier, and the correlation identifier of the execution. Those identifiers MUST be opaque:
the contact UUID, never the URN.

**Rationale**: an error without identifying context can be counted but not investigated, an
error that carries a phone number or token creates a new data-exposure incident, and a failure
caught and discarded disappears without a trace. Opaque identifiers give exactly the filtering
an investigation needs and keep reports free of personal data.

### XIII. Security and Secrets

Secrets MUST never be committed to the repository, including tests, documentation examples,
and `specs/`; test fixtures MUST use obviously fake values. At runtime, secrets MUST reach
toolkit code only through what the platform injects (`context.credentials`,
`context.project`, or environment variables) and MUST NOT have hard-coded defaults; CI secrets
(`PYPI_TOKEN`, `CODECOV_TOKEN`) MUST live in GitHub Actions secrets. Access MUST follow least
privilege: a credential read from `Context` MUST be sent only to the service it belongs to.
Dependencies MUST come only from PyPI through Poetry, MUST stay pinned in `poetry.lock`, and
MUST be checked for known vulnerabilities before merge.

**Rationale**: the toolkit handles project tokens and third-party credentials on behalf of
every agent built with it; one leaked or misrouted token compromises a whole project.
Prevention is far cheaper than remediation.

### XIV. Specification Traceability

An engineering spec (`specs/<NNN-feature>/spec.md`) either derives from a product spec or
originates in engineering. Both are regular paths; neither requires a justification, and
either may follow the full or the lite Spec Kit cycle.

When the change has a product spec, the engineering spec MUST derive from exactly one approved
product spec and MUST reference it through an immutable, pinned version (commit or tag); a
mutable URL or ID alone MUST NOT be used. The product spec MUST exist and be tagged before its
engineering spec is created. The engineering spec MUST NOT redefine the "what" it inherits:
problem, scope, success criteria, and binding decisions belong to the product spec. A
technical architecture document SHOULD be produced for non-trivial features; when it exists it
MUST be linked from the engineering spec, also pinned by commit/tag, but its absence MUST NOT
block the engineering spec. Such a spec MUST open with an inheritance section in exactly this
format:

```
## Inheritance from Product Spec
- Product Spec: <title> — <URL>
- Pinned version: <commit/tag>
- Architecture doc: <none | URL + commit/tag>
- Inherited binding decisions: <short list>
- Scope of this spec: <slice implemented by this repo>
- Divergences: <none | link to amendment>
```

An engineering spec without a product spec — a hotfix, a fix, technical debt, or a
toolkit-internal capability such as `weni.flows.FlowsClient` — states its own "what" and MUST
open with an origin section in exactly this format:

```
## Origin Without Product Spec
- Product Spec: none
- Problem: <what is wrong or missing, in one or two sentences>
- Acceptance criteria: <observable outcomes that prove the change is done>
```

**Rationale**: traceability from intent to technical execution keeps decisions auditable.
When the change is born in product, pinning the product spec version guarantees every team
implements the same version of the feature; when it is born in engineering, the spec itself is
the origin and its acceptance criteria are what the change is verified against. A fixed
opening format for each path keeps the origin machine-checkable across repositories, and an
optional architecture doc avoids blocking delivery on ceremony when the design is trivial.

### XV. No Silent Divergence

When a technical need contradicts something inherited from the product spec — scope, success
criteria, or a binding decision — the divergence MUST NOT be implemented silently in code. It
MUST be raised as an amendment in the product repository and recorded in the `Divergences`
field of the engineering spec's inheritance section, linking to that amendment. Once the
amendment is approved and produces a new tag, the engineering spec's `Pinned version` MUST be
updated to it. A technical difference that contradicts nothing inherited is an implementation
decision, not a divergence, and MUST be recorded in the engineering spec or plan. This
principle applies only to engineering specs derived from a product spec; a spec that opens
with "Origin Without Product Spec" inherits nothing it could diverge from.

**Rationale**: with the product spec as the single source of truth, a silent code deviation
makes intent and implementation drift apart with no audit trail. Routing divergences through
amendments keeps every decision traceable to an agreed change.

### XVI. Version Control and Review

All code MUST enter `main` through a pull request. A merge MUST require at least one approved
review and a green run of `.github/workflows/ci.yml` across the supported Python matrix
(3.10–3.13). Direct pushes to `main` MUST be blocked via GitHub branch protection. `main` MUST
remain releasable at all times. Reviewers MUST verify compliance with this constitution and
flag violations explicitly rather than approving with reservations.

A pull request MUST stay below 2,000 changed lines (additions plus deletions), excluding
machine-generated artifacts such as `poetry.lock`; larger changes MUST be split into smaller,
reviewable pull requests — stacked with Graphite (`gt`, via `/speckit-git-submit`) or
sequential — each leaving `main` in a working state.

**Rationale**: the policy is only real when the platform enforces it. Peer review and a
protected `main` keep history auditable and stop unreviewed changes from being tagged and
published to PyPI. Keeping pull requests small preserves human and automated review quality,
reduces merge conflicts, and makes regressions easier to isolate and revert.

### XVII. Contained Changes

A change MUST be limited to the context it was asked to address. Refactoring, renaming,
reformatting (including `ruff format` over untouched files), lint or tooling configuration
changes, gate tooling upgrades (ruff, mypy, pytest), and behavior adjustments outside that
context MUST NOT ride along; each belongs to its own PR. This principle governs the scope of a
change as a whole; XVIII governs how it is divided into commits, and a change that stays in
scope MAY span several commits.

**Rationale**: a change that reaches beyond its stated scope is a change nobody reviewed on
purpose. It hides the intended fix inside unrelated edits and turns a revert into a choice
between losing the fix and keeping an unrelated regression.

### XVIII. Commit Messages

Commits MUST follow Conventional Commits format: `<type>: <description>`. Allowed types:
`feat`, `fix`, `docs`, `refactor`, `test`, `chore`. The description MUST be imperative,
specific, and no longer than 50 characters. Commits MUST be atomic: one logical change per
commit. The previously used `tests:` and `build:` types MUST NOT be used; use `test:` for test
changes and `chore:` for version bumps, releases, and build changes.

**Rationale**: conventional commits enable automated changelog generation and semantic
versioning; atomic commits simplify bisecting, reverting, and reviewing.

### XIX. Proportional Design

Every change MUST use the simplest design that satisfies the current specification within the
established `weni` architecture (V). Abstractions, indirection layers, extension points, or
configuration flags MUST NOT be introduced for hypothetical future needs when only one
concrete use case exists, unless an architectural boundary of the project requires them (such
as the facade → sender → client split). Every decision encoded in code or configuration — a
base URL, an endpoint path, a default, an allowed-method set — MUST have a single source of
truth in the repository (e.g. `VtexSender.ALLOWED_METHODS`), whereas incidental duplication
MAY remain local when extracting it would create premature coupling. Root causes MUST be fixed
rather than masked with workarounds, and redundant checks SHOULD NOT repeat invariants already
enforced by types, by an inner layer, or by the upstream API (a facade SHOULD NOT re-validate
what its sender already validates).

**Rationale**: speculative abstractions, pass-through wrappers, and redundant defensive checks
add cognitive and maintenance cost to a public library without solving a real problem today.
A single source of truth per decision prevents drift between facades, senders, and docs, and
waiting for concrete use cases before abstracting keeps coupling low.

### XX. Verification Integrity

Tests and automated checks MUST verify real behavior and MUST fail when the behavior,
contract, or guard they cover regresses. A test MUST NOT mock, stub, or bypass the subject,
validation, or error translation it claims to prove: mocks belong only at the HTTP boundary
(`requests`), never on the sender, client, or facade under test. The per-change suite
(`poetry run pytest` in `.github/workflows/ci.yml`) MUST be deterministic and hermetic: Flows,
Retail, VTEX, Lambda, and any other network dependency MUST be stubbed, and tests MUST NOT
perform real network calls. A suite that intentionally exercises real dependencies MAY exist
only if it is marked as such (a dedicated pytest marker excluded from the default run), runs
in a separate CI stage, and never targets production projects or credentials. Failing checks,
lint rules (`# noqa`), type checks (`# type: ignore`), tests (`skip`/`xfail`), or the coverage
gate MUST NOT be silenced or skipped without an adjacent written justification.

**Rationale**: a green suite that mocks away the mechanism under test, passes through
regressions, or disables quality gates creates false confidence where defects hide. Hermetic
boundaries keep CI fast, reproducible across the Python matrix, and independent of platform
outages, while a separately labeled stage can still prove the real wiring that stubs cannot.

### XXI. Explicit, Scoped Authorization

The toolkit exposes no HTTP endpoints of its own; authorization is enforced by the platform
APIs it calls, and toolkit code MUST preserve the scope boundary those APIs rely on. Every
outbound request MUST be authenticated with the credentials of the project executing the
tool; identifiers that define scope — project UUID, channel UUID, the contact URN that a
contact operation targets — MUST come from the platform-injected `Context`, and MUST NOT be
overridable from tool parameters or other LLM-filled input. A missing or empty scope value
MUST fail with a typed configuration error rather than fall back to a broader or default
scope. Server-owned fields (e.g. a contact's `uuid`, `urns` on update) MUST NOT be writable
from external input.

If this repository ever ships an HTTP-serving component, every endpoint MUST declare an
explicit, resource-scoped permission and deny by default, expose only the methods its
contract requires, and record any unauthenticated endpoint's dedicated permission and
justification in its engineering spec. In Django REST Framework, `IsAuthenticated` and
`AllowAny` MUST NOT be used in any form — in `permission_classes`, the `@permission_classes`
decorator, `DEFAULT_PERMISSION_CLASSES`, composed with `&`/`|`, or as a base class — nor any
custom permission that grants unconditionally; `DEFAULT_PERMISSION_CLASSES` MUST be set
explicitly.

**Rationale**: an agent tool runs with a project token on behalf of a conversation; letting
conversation-controlled input choose the project or contact a request targets would turn the
toolkit into a cross-tenant pivot that no server-side check can tell apart from legitimate
use. Naming the forbidden DRF permissions keeps the rule mechanically checkable should a
serving component ever be added.

### XXII. Backward-Compatible Data Evolution

The toolkit owns no database schema. The data it persists in external stores — Flows contact
fields it writes, the `custom_data` and payload shapes it sends to broadcasts, and the result,
event, and trace shapes it hands to the platform — MUST evolve backward-compatibly with the
toolkit versions already deployed in agents, so that agents on different releases can read and
write the same data during a rollout or rollback. Renaming, removing, or changing the type or
meaning of such a field MUST follow an expand-and-contract sequence across separate releases
(write both, migrate readers, then stop writing the old one), announced under `Deprecated` in
`CHANGELOG.md` (VI). If the repository ever owns a schema, migrations MUST ship with the code
that requires them, stay compatible with the deployed version, and add or remove indexes on
existing tables with non-blocking operations, unless downtime is explicitly approved in the
engineering spec.

**Rationale**: agents upgrade the toolkit independently, so several versions read and write
the same contacts and platform payloads at once. A field changed in a single step breaks every
agent still on the previous release and makes rollback lose data.

## Quality Gates

The following gates MUST pass locally and in CI before any merge to `main`:

1. `poetry run ruff check .` — zero violations (IV)
2. `poetry run mypy weni` — zero errors (II)
3. `poetry run pytest` — all tests pass, hermetic (XX), total coverage >= 95% and not
   decreasing (III)
4. Dependency vulnerability check — no known vulnerabilities in `poetry.lock` (XIII)
5. At least one approved review (XVI)
6. Pull request below 2,000 changed lines, excluding machine-generated artifacts (XVI)

A PR that fails any gate MUST NOT be merged, regardless of urgency, and no gate MUST be
silenced to make it pass without a written justification (XX). Gate tooling versions are
pinned by `poetry.lock`; upgrades MUST land in dedicated PRs so that rule changes are
reviewable in isolation (XVII).

## Development Workflow

- Features follow the Spec Kit flow (specify → clarify → plan → tasks → implement) in
  sequentially numbered directories `specs/NNN-feature/` on matching feature branches; each
  spec opens with either the inheritance or the origin section (XIV) and declares its peak
  load (XI).
- Work larger than one reviewable PR is split into a Graphite stack submitted with
  `/speckit-git-submit` (XVI).
- Releases: bump `version` in `pyproject.toml` (VI), add the `CHANGELOG.md` entry (VII), merge
  to `main`, then push a tag equal to the version (`X.Y.Z`, or `X.Y.ZaN` for pre-releases);
  `.github/workflows/cd.yml` builds, publishes to PyPI, and creates the GitHub release.
- Every user-visible change updates `CHANGELOG.md` and, when the public API changes, the README
  or `docs/` pages (VII).

## Governance

This constitution supersedes ad-hoc practices for all work in this repository. It is
synthesized from the VTEX CX root engineering constitution and the backend constitution
(`weni-ai/vtex-cx-engineering-constitutions`), instantiated for this library. On conflict,
precedence is root engineering constitution > backend constitution > project-specific rules;
a project rule MAY specialize a base article but MUST NOT weaken it unless the exception and
its justification are stated in the article itself.

Spec Kit artifacts (specs, plans, tasks) MUST be checked against these principles. The
plan-phase Constitution Check gate MUST cite the specific principle by number for any flagged
violation; unjustifiable violations MUST be simplified out of the design before
implementation, and justified ones MUST be recorded in the plan's Complexity Tracking table.
`/speckit-analyze` treats any conflict with a MUST as CRITICAL.

Amendments are made by editing `.specify/memory/constitution.md` in a dedicated PR that
documents the motivation and migration impact. Changes to the base constitutions are pulled by
re-running `setup-engineering`, not by hand-editing base-derived text. Versioning of this
document follows SemVer: MAJOR for principle removals or redefinitions, MINOR for new or
materially expanded principles or sections, PATCH for clarifications and wording fixes.
Compliance is reviewed continuously in code review and at each Spec Kit phase gate.

**Version**: 3.0.0 | **Ratified**: 2026-06-10 | **Last Amended**: 2026-12-16
