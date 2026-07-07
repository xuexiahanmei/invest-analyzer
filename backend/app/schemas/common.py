"""Shared response envelopes: ApiResponse / PageResponse.

Mirrors the template's unified response format so every endpoint returns the
same shape: { success, message, data, error, timestamp }.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Generic, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetails(BaseModel):
    code: str
    details: Optional[str] = None


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    message: Optional[str] = None
    data: Optional[T] = None
    error: Optional[ErrorDetails] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def ok(cls, data: Optional[T] = None, message: str = "操作成功") -> "ApiResponse[T]":
        return cls(success=True, message=message, data=data)

    @classmethod
    def fail(
        cls, message: str, code: str = "ERROR", details: Optional[str] = None
    ) -> "ApiResponse[T]":
        return cls(success=False, message=message, error=ErrorDetails(code=code, details=details))


class PageResponse(BaseModel, Generic[T]):
    content: list[T]
    page: int
    size: int
    total_elements: int
    total_pages: int
