import json
import os
from decimal import Decimal

CORS_ORIGIN = os.getenv("CORS_ORIGIN", "*")

CORS_HEADERS = {
    "Access-Control-Allow-Origin": CORS_ORIGIN,
    "Access-Control-Allow-Headers": "Content-Type,Authorization,X-User-Id",
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
}

def _json_default(value):
    """DynamoDB trả số dạng Decimal, json.dumps không tự xử lý được."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def create_response(status_code, body, headers=None):
    response_headers = {
        "Content-Type": "application/json",
        **CORS_HEADERS
    }

    if headers:
        response_headers.update(headers)

    return {
        "statusCode": status_code,
        "headers": response_headers,
        "body": json.dumps(body, ensure_ascii=False, default=_json_default)
    }


def success(data=None, status_code=200, message="Success"):
    body = {
        "success": True,
        "message": message,
        "data": data
    }

    return create_response(status_code, body)


def error(message, status_code=400, details=None):
    body = {
        "success": False,
        "message": message
    }

    if details is not None:
        body["details"] = details

    return create_response(status_code, body)


def cors_response():
    return {
        "statusCode": 200,
        "headers": CORS_HEADERS,
        "body": ""
    }