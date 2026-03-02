# Petstore API — System Description

The Petstore is a Python (FastAPI) REST API that manages three resource types: **Pets**, **Store Orders**, and **Users**. It follows standard RESTful conventions with JSON request and response bodies. Data is stored in-memory (resets on restart).

All endpoints are served under the `/api/v3` base path. A `/health` endpoint returns `{"status": "ok"}`.

## Implementation Status

The app starts deliberately incomplete. Only these endpoints are implemented:

- `GET /health` — health check
- `GET /api/v3/pet/findByStatus` — find pets by status

All other endpoints return **501 Not Implemented**. The coder agent should implement them iteratively as tests fail.

## Source Code

The application lives in `examples/petstore/app/`:
- `app/main.py` — FastAPI routes (this is the file the coder agent should patch)
- `app/models.py` — Pydantic models matching the OpenAPI contract
- `app/store.py` — Thread-safe in-memory data store with full CRUD methods

The `store.py` already has all CRUD methods implemented. The coder agent only needs to wire them into the route handlers in `main.py`.

## Resource Model

### Pet

A pet has a unique numeric `id` (auto-generated), a required `name`, required `photoUrls` array, an optional `category`, optional `tags`, and a `status` field (`available`, `pending`, or `sold`).

**Lifecycle:**
1. Created via `POST /api/v3/pet` with `name` and `photoUrls`. The server auto-generates an `id`.
2. Can be updated via `PUT /api/v3/pet` (full replacement by ID).
3. Can be queried by ID (`GET /api/v3/pet/{petId}`), by status (`GET /api/v3/pet/findByStatus`), or by tags (`GET /api/v3/pet/findByTags`).
4. Deleted via `DELETE /api/v3/pet/{petId}`.

### Order

An order represents a purchase of a pet. It has an `id`, `petId`, `quantity`, `shipDate`, `status` (`placed`, `approved`, `delivered`), and `complete` flag.

**Lifecycle:**
1. Created via `POST /api/v3/store/order`.
2. Queried by ID via `GET /api/v3/store/order/{orderId}`.
3. Deleted via `DELETE /api/v3/store/order/{orderId}`.
4. Inventory (aggregated counts by status) via `GET /api/v3/store/inventory`.

**Constraint:** Order IDs are auto-generated integers.

### User

A user has `id`, `username`, `firstName`, `lastName`, `email`, `password`, `phone`, and `userStatus`.

**Lifecycle:**
1. Created via `POST /api/v3/user` or in batch via `POST /api/v3/user/createWithList`.
2. Queried by username via `GET /api/v3/user/{username}`.
3. Updated via `PUT /api/v3/user/{username}`.
4. Deleted via `DELETE /api/v3/user/{username}`.
5. Login via `GET /api/v3/user/login?username=...&password=...`.
6. Logout via `GET /api/v3/user/logout`.

## Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/v3/pet` | Add a new pet |
| PUT | `/api/v3/pet` | Update an existing pet |
| GET | `/api/v3/pet/findByStatus?status=` | Find pets by status |
| GET | `/api/v3/pet/findByTags?tags=` | Find pets by tags |
| GET | `/api/v3/pet/{petId}` | Get pet by ID |
| DELETE | `/api/v3/pet/{petId}` | Delete a pet |
| GET | `/api/v3/store/inventory` | Get inventory counts by status |
| POST | `/api/v3/store/order` | Place an order |
| GET | `/api/v3/store/order/{orderId}` | Get order by ID |
| DELETE | `/api/v3/store/order/{orderId}` | Delete an order |
| POST | `/api/v3/user` | Create a user |
| POST | `/api/v3/user/createWithList` | Create users in batch |
| GET | `/api/v3/user/login` | Log in |
| GET | `/api/v3/user/logout` | Log out |
| GET | `/api/v3/user/{username}` | Get user by username |
| PUT | `/api/v3/user/{username}` | Update user |
| DELETE | `/api/v3/user/{username}` | Delete user |

## Content Types

- All request and response bodies use `application/json`.

## Error Handling

- **400** — Invalid input (malformed request, invalid ID format).
- **404** — Resource not found (pet, order, or user does not exist).
- **422** — Validation exception (schema violation).
- **501** — Endpoint not yet implemented (this is the starting state for most endpoints).

## Authentication

No authentication is enforced. The login endpoint returns a session string and rate-limit headers.

## Behavioral Notes

- All IDs (pet, order, user) are auto-generated integers.
- Data is in-memory only — restarting the server resets all state.
- The app seeds 3 pets on startup (IDs 1–3) so `findByStatus` returns data immediately.
- Store inventory returns a map of status strings to integer counts.
- Login returns `X-Rate-Limit` and `X-Expires-After` headers per the OpenAPI contract.
