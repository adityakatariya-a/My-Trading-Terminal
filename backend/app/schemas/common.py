"""Shared validation helpers for request schemas."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, StringConstraints

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def _validate_email(value: str) -> str:
    normalised = value.strip().lower()
    if not _EMAIL_RE.match(normalised):
        raise ValueError("must be a valid email address")
    return normalised


Email = Annotated[str, StringConstraints(max_length=320), AfterValidator(_validate_email)]


def validate_password(value: str) -> str:
    if len(value) < 8:
        raise ValueError("must be at least 8 characters")
    if len(value) > 128:
        raise ValueError("must be at most 128 characters")
    if not re.search(r"[A-Za-z]", value):
        raise ValueError("must contain at least one letter")
    if not re.search(r"\d", value):
        raise ValueError("must contain at least one digit")
    return value


Password = Annotated[str, AfterValidator(validate_password)]
