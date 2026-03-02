"""Pydantic models for the Petstore API — matches the OpenAPI contract."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class PetStatus(str, Enum):
    available = "available"
    pending = "pending"
    sold = "sold"


class OrderStatus(str, Enum):
    placed = "placed"
    approved = "approved"
    delivered = "delivered"


class Category(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None


class Tag(BaseModel):
    id: Optional[int] = None
    name: Optional[str] = None


class Pet(BaseModel):
    id: Optional[int] = None
    name: str
    category: Optional[Category] = None
    photoUrls: list[str]
    tags: Optional[list[Tag]] = None
    status: Optional[PetStatus] = None


class Order(BaseModel):
    id: Optional[int] = None
    petId: Optional[int] = None
    quantity: Optional[int] = None
    shipDate: Optional[datetime] = None
    status: Optional[OrderStatus] = None
    complete: Optional[bool] = False


class User(BaseModel):
    id: Optional[int] = None
    username: Optional[str] = None
    firstName: Optional[str] = None
    lastName: Optional[str] = None
    email: Optional[str] = None
    password: Optional[str] = None
    phone: Optional[str] = None
    userStatus: Optional[int] = None


class ApiResponse(BaseModel):
    code: int
    type: str
    message: str
