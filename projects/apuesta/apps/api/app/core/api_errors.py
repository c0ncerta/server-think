from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

_STATUS_CODE_MAP = {
    400: 'BAD_REQUEST',
    401: 'UNAUTHORIZED',
    403: 'FORBIDDEN',
    404: 'NOT_FOUND',
    409: 'CONFLICT',
    410: 'GONE',
    422: 'VALIDATION_ERROR',
    429: 'RATE_LIMITED',
    500: 'INTERNAL_ERROR',
    503: 'SERVICE_UNAVAILABLE',
}


def _default_message_for_status(status_code: int) -> str:
    return {
        400: 'Bad request.',
        401: 'Unauthorized.',
        403: 'Forbidden.',
        404: 'Resource not found.',
        409: 'Request conflict.',
        410: 'Resource retired.',
        422: 'Request validation failed.',
        429: 'Too many requests.',
        500: 'Internal server error.',
        503: 'Service unavailable.',
    }.get(status_code, 'Request failed.')


def _normalize_http_exception_detail(detail: Any, status_code: int) -> tuple[str, str, list[Any]]:
    default_code = _STATUS_CODE_MAP.get(status_code, 'REQUEST_ERROR')
    default_message = _default_message_for_status(status_code)

    if isinstance(detail, str):
        if status_code == 404 and detail.strip().lower() == 'not found':
            return default_code, default_message, []
        return default_code, detail, []

    if isinstance(detail, dict):
        nested_error = detail.get('error')
        if isinstance(nested_error, dict):
            code = str(nested_error.get('code') or default_code)
            message = str(nested_error.get('message') or detail.get('message') or default_message)
            nested_details = nested_error.get('details')
            if isinstance(nested_details, list):
                return code, message, nested_details
            if nested_details is None:
                return code, message, []
            return code, message, [nested_details]

        code = str(detail.get('code') or default_code)
        message = str(detail.get('message') or detail.get('detail') or default_message)
        details = detail.get('details')
        if isinstance(details, list):
            return code, message, details
        return code, message, [detail]

    if isinstance(detail, list):
        return default_code, default_message, detail

    return default_code, default_message, []


def build_error_payload(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[Any] | None = None,
) -> dict[str, Any]:
    return {
        'detail': message,
        'error': {
            'code': code,
            'message': message,
            'details': details or [],
        },
    }


async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    code, message, details = _normalize_http_exception_detail(exc.detail, exc.status_code)
    return JSONResponse(
        status_code=exc.status_code,
        headers=exc.headers,
        content=build_error_payload(
            status_code=exc.status_code,
            code=code,
            message=message,
            details=details,
        ),
    )


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {
            'loc': [str(part) for part in error.get('loc', ())],
            'message': error.get('msg', 'Invalid value'),
            'type': error.get('type', 'validation_error'),
        }
        for error in exc.errors()
    ]
    message = 'Request validation failed.'
    return JSONResponse(
        status_code=422,
        content=build_error_payload(
            status_code=422,
            code='VALIDATION_ERROR',
            message=message,
            details=details,
        ),
    )


async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception('Unhandled API exception: %s', exc)
    message = _default_message_for_status(500)
    return JSONResponse(
        status_code=500,
        content=build_error_payload(
            status_code=500,
            code='INTERNAL_ERROR',
            message=message,
            details=[],
        ),
    )
