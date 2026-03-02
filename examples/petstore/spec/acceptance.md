# Petstore API — Acceptance Criteria

DETERMINISM_OPTIONAL

These criteria define the full target behavior. The app starts incomplete — most will fail initially and should be implemented iteratively.

## Pet CRUD

### AC-PET-01: Create Pet ❌ (not yet implemented)
- `POST /api/v3/pet` with valid `name` and `photoUrls` returns 200.
- Response body contains `id`, `name`, `photoUrls`, and `status`.
- The server auto-generates a numeric `id`.

### AC-PET-02: Get Pet by ID ❌ (not yet implemented)
- `GET /api/v3/pet/{petId}` with a valid ID returns 200.
- Response body matches the pet that was created.
- `GET /api/v3/pet/{petId}` with a non-existent ID returns 404.

### AC-PET-03: Update Pet ❌ (not yet implemented)
- `PUT /api/v3/pet` with a valid pet object (including `id`) returns 200.
- The updated fields are reflected in a subsequent `GET`.

### AC-PET-04: Delete Pet ❌ (not yet implemented)
- `DELETE /api/v3/pet/{petId}` with a valid ID returns 200.
- A subsequent `GET /api/v3/pet/{petId}` returns 404.

### AC-PET-05: Find by Status ✅ (implemented)
- `GET /api/v3/pet/findByStatus?status=available` returns 200.
- Response is a JSON array.
- All returned pets have `status` equal to `"available"`.

### AC-PET-06: Find by Tags ❌ (not yet implemented)
- `GET /api/v3/pet/findByTags?tags=tag1` returns 200.
- Response is a JSON array.

## Store Orders

### AC-ORD-01: Place Order ❌ (not yet implemented)
- `POST /api/v3/store/order` with valid body returns 200.
- Response contains `id`, `petId`, `quantity`, `status`.

### AC-ORD-02: Get Order by ID ❌ (not yet implemented)
- `GET /api/v3/store/order/{orderId}` with a valid ID returns 200.
- Response matches the placed order.

### AC-ORD-03: Delete Order ❌ (not yet implemented)
- `DELETE /api/v3/store/order/{orderId}` with a valid ID returns 200.
- A subsequent `GET` returns 404.

### AC-ORD-04: Get Inventory ❌ (not yet implemented)
- `GET /api/v3/store/inventory` returns 200.
- Response is a JSON object (map of status to count).

### AC-ORD-05: Order Not Found ❌ (not yet implemented)
- `GET /api/v3/store/order/99999` returns 404.

## User Management

### AC-USR-01: Create User ❌ (not yet implemented)
- `POST /api/v3/user` with valid body returns 200.
- Response contains `id` and `username`.

### AC-USR-02: Get User by Username ❌ (not yet implemented)
- `GET /api/v3/user/{username}` returns 200 for an existing user.
- Response matches the created user's fields.

### AC-USR-03: Update User ❌ (not yet implemented)
- `PUT /api/v3/user/{username}` with updated fields returns 200.
- Subsequent `GET` reflects the changes.

### AC-USR-04: Delete User ❌ (not yet implemented)
- `DELETE /api/v3/user/{username}` returns 200.
- Subsequent `GET /api/v3/user/{username}` returns 404.

### AC-USR-05: Login ❌ (not yet implemented)
- `GET /api/v3/user/login?username=...&password=...` returns 200.
- Response includes `X-Rate-Limit` and `X-Expires-After` headers.

### AC-USR-06: Logout ❌ (not yet implemented)
- `GET /api/v3/user/logout` returns 200.

### AC-USR-07: User Not Found ❌ (not yet implemented)
- `GET /api/v3/user/nonexistentuser` returns 404.

## Error Contract

### AC-ERR-01: All error responses return valid JSON or empty body.
### AC-ERR-02: No 5xx errors for valid but not-found requests (expect 404, not 500).
### AC-ERR-03: Malformed JSON in request body returns 400 or 422, never 500.
### AC-ERR-04: Unimplemented endpoints should be fixed, not left as 501.
