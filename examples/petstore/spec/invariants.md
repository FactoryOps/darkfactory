# Petstore API — Invariants

These invariants must hold at all times. Any violation is a critical defect.

## I-01: CRUD Consistency
A resource created via POST must be retrievable via GET with the same ID/key.
A resource deleted via DELETE must return 404 on subsequent GET.

## I-02: Status Enum Integrity
Pet `status` must always be one of: `available`, `pending`, `sold`.
Order `status` must always be one of: `placed`, `approved`, `delivered`.

## I-03: Required Fields Present
Every Pet response must contain `id`, `name`, and `photoUrls`.
Every Order response must contain `id`, `petId`, `quantity`, and `status`.
Every User response must contain `id` and `username`.

## I-04: ID Stability
A pet's `id` must not change between creation and retrieval.
A user's `username` must not change between creation and retrieval.

## I-05: Content-Type Contract
All successful JSON responses must include `Content-Type: application/json` (or a compatible variant).

## I-06: No Silent Data Loss
An update (`PUT`) must not silently drop required fields.
After `PUT /api/v3/pet` with a full pet object, `GET` must return all fields that were sent.

## I-07: Error Code Ranges
- Valid requests with non-existent resources → 404 (never 500).
- Malformed input → 400 or 422 (never 500).
- The API must never return 5xx for well-formed client requests.

## I-08: Idempotent GET
GET requests must not modify server state. Repeated GET calls with the same parameters must return the same result (absent concurrent writes).

## I-09: Array Response Consistency
`findByStatus` and `findByTags` must always return a JSON array (even if empty).

## I-10: Inventory Reflects State
`GET /api/v3/store/inventory` must return a JSON object. Counts must be non-negative integers.
