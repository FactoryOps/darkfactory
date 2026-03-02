"""In-memory data store for the Petstore API."""

from __future__ import annotations

import threading
from typing import Optional

from app.models import Order, Pet, User


class Store:
    """Thread-safe in-memory store for pets, orders, and users."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pets: dict[int, Pet] = {}
        self._orders: dict[int, Order] = {}
        self._users: dict[str, User] = {}  # keyed by username
        self._next_pet_id = 1
        self._next_order_id = 1
        self._next_user_id = 1

    # ── Pets ──────────────────────────────────────────────────────────

    def add_pet(self, pet: Pet) -> Pet:
        with self._lock:
            if pet.id is None or pet.id == 0:
                pet.id = self._next_pet_id
                self._next_pet_id += 1
            else:
                if pet.id >= self._next_pet_id:
                    self._next_pet_id = pet.id + 1
            self._pets[pet.id] = pet
            return pet

    def get_pet(self, pet_id: int) -> Optional[Pet]:
        with self._lock:
            return self._pets.get(pet_id)

    def update_pet(self, pet: Pet) -> Optional[Pet]:
        with self._lock:
            if pet.id is None or pet.id not in self._pets:
                return None
            self._pets[pet.id] = pet
            return pet

    def delete_pet(self, pet_id: int) -> bool:
        with self._lock:
            return self._pets.pop(pet_id, None) is not None

    def find_pets_by_status(self, status: str) -> list[Pet]:
        with self._lock:
            return [p for p in self._pets.values() if p.status and p.status.value == status]

    def find_pets_by_tags(self, tags: list[str]) -> list[Pet]:
        with self._lock:
            result = []
            for p in self._pets.values():
                if p.tags:
                    pet_tag_names = {t.name for t in p.tags if t.name}
                    if pet_tag_names & set(tags):
                        result.append(p)
            return result

    def get_inventory(self) -> dict[str, int]:
        with self._lock:
            counts: dict[str, int] = {}
            for p in self._pets.values():
                s = p.status.value if p.status else "unknown"
                counts[s] = counts.get(s, 0) + 1
            return counts

    # ── Orders ────────────────────────────────────────────────────────

    def place_order(self, order: Order) -> Order:
        with self._lock:
            if order.id is None or order.id == 0:
                order.id = self._next_order_id
                self._next_order_id += 1
            else:
                if order.id >= self._next_order_id:
                    self._next_order_id = order.id + 1
            self._orders[order.id] = order
            return order

    def get_order(self, order_id: int) -> Optional[Order]:
        with self._lock:
            return self._orders.get(order_id)

    def delete_order(self, order_id: int) -> bool:
        with self._lock:
            return self._orders.pop(order_id, None) is not None

    # ── Users ─────────────────────────────────────────────────────────

    def create_user(self, user: User) -> User:
        with self._lock:
            if user.id is None or user.id == 0:
                user.id = self._next_user_id
                self._next_user_id += 1
            else:
                if user.id >= self._next_user_id:
                    self._next_user_id = user.id + 1
            if user.username:
                self._users[user.username] = user
            return user

    def get_user(self, username: str) -> Optional[User]:
        with self._lock:
            return self._users.get(username)

    def update_user(self, username: str, user: User) -> Optional[User]:
        with self._lock:
            if username not in self._users:
                return None
            user.username = username
            self._users[username] = user
            return user

    def delete_user(self, username: str) -> bool:
        with self._lock:
            return self._users.pop(username, None) is not None
