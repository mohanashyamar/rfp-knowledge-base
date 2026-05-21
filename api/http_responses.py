"""Shared OpenAPI response maps for documented HTTPException status codes."""

HTTP_400 = {400: {"description": "Bad request"}}
HTTP_403 = {403: {"description": "Forbidden"}}
HTTP_409 = {409: {"description": "Conflict"}}
HTTP_415 = {415: {"description": "Unsupported media type"}}
HTTP_422 = {422: {"description": "Unprocessable entity"}}
HTTP_500 = {500: {"description": "Internal server error"}}
HTTP_502 = {502: {"description": "Upstream provider error"}}
HTTP_503 = {503: {"description": "Service unavailable"}}
