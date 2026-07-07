from __future__ import annotations

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

_EMAIL_PATTERN = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)


def _normalize_email(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError('Input should be a valid string.')
    return value.strip().lower()


def _validate_email(value: str) -> str:
    if not _EMAIL_PATTERN.fullmatch(value):
        raise ValueError('Value is not a valid email address.')
    return value


NormalizedEmail = Annotated[
    str,
    BeforeValidator(_normalize_email),
    AfterValidator(_validate_email),
    Field(min_length=3, max_length=320),
]


class AuthCodeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: NormalizedEmail


class AuthCodeRequestResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ok: bool = True
    message: str


class AuthCodeVerifyRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: NormalizedEmail
    code: str = Field(min_length=4, max_length=12)


class AuthCodeVerifyResponse(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str
    role: str


__all__ = ['AuthCodeRequest', 'AuthCodeRequestResponse', 'AuthCodeVerifyRequest', 'AuthCodeVerifyResponse']
