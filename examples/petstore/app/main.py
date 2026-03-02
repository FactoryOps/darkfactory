"""
Petstore API — Deliberately Incomplete Implementation

This server starts with only:
  - GET /health
  - GET /api/v3/pet/findByStatus

All other endpoints return 501 Not Implemented.
Dark Factory will discover missing endpoints, generate failing tests,
and the coder agent will iteratively implement them.
"""

from __future__ import annotations

from fastapi import FastAPI, Query, Path, Request
from fastapi.responses import JSONResponse

from app.models import Pet, Order, User, ApiResponse, PetStatus
from app.store import Store

app = FastAPI(title="Petstore API", version="0.1.0")
store = Store()


# ── Seed data ─────────────────────────────────────────────────────────
def _seed() -> None:
    """Pre-populate a few pets so findByStatus returns data."""
    store.add_pet(Pet(id=1, name="Rex", photoUrls=["https://example.com/rex.jpg"],
                      status=PetStatus.available))
    store.add_pet(Pet(id=2, name="Mittens", photoUrls=["https://example.com/mittens.jpg"],
                      status=PetStatus.available))
    store.add_pet(Pet(id=3, name="Goldie", photoUrls=["https://example.com/goldie.jpg"],
                      status=PetStatus.sold))

_seed()


# ── Health ────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── Pet endpoints ─────────────────────────────────────────────────────

@app.get("/api/v3/pet/findByStatus")
def find_pets_by_status(status: str = Query(default="available")):
    """IMPLEMENTED — Returns pets filtered by status."""
    pets = store.find_pets_by_status(status)
    return [p.model_dump(exclude_none=True) for p in pets]


@app.get("/api/v3/pet/findByTags")
def find_pets_by_tags(tags: list[str] = Query(default=[])):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: findByTags"})


@app.post("/api/v3/pet")
async def add_pet(request: Request):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: addPet"})


@app.put("/api/v3/pet")
async def update_pet(request: Request):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: updatePet"})


@app.get("/api/v3/pet/{pet_id}")
def get_pet_by_id(pet_id: int = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: getPetById"})


@app.delete("/api/v3/pet/{pet_id}")
def delete_pet(pet_id: int = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: deletePet"})


# ── Store endpoints ───────────────────────────────────────────────────

@app.get("/api/v3/store/inventory")
def get_inventory():
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: getInventory"})


@app.post("/api/v3/store/order")
async def place_order(request: Request):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: placeOrder"})


@app.get("/api/v3/store/order/{order_id}")
def get_order_by_id(order_id: int = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: getOrderById"})


@app.delete("/api/v3/store/order/{order_id}")
def delete_order(order_id: int = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: deleteOrder"})


# ── User endpoints ────────────────────────────────────────────────────

@app.post("/api/v3/user")
async def create_user(request: Request):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: createUser"})


@app.post("/api/v3/user/createWithList")
async def create_users_with_list(request: Request):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: createUsersWithList"})


@app.get("/api/v3/user/login")
def login_user(username: str = Query(default=""), password: str = Query(default="")):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: loginUser"})


@app.get("/api/v3/user/logout")
def logout_user():
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: logoutUser"})


@app.get("/api/v3/user/{username}")
def get_user_by_name(username: str = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: getUserByName"})


@app.put("/api/v3/user/{username}")
async def update_user(username: str = Path(...), request: Request = None):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: updateUser"})


@app.delete("/api/v3/user/{username}")
def delete_user(username: str = Path(...)):
    return JSONResponse(status_code=501, content={"code": 501, "message": "Not implemented: deleteUser"})
