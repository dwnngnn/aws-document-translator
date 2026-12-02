
import json
import os


CORS_ORIGIN = os.getenv("CORS_ORIGIN", "*")

CORS_HEADERS = {
    "Access-Control-Allow-Origin": CORS_ORIGIN,
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
}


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
        "body": json.dumps(body, ensure_ascii=False)
    }


def success_response(data=None, message="Success", status_code=200):
    body = {
        "success": True,
        "message": message,
        "data": data
    }

    return create_response(status_code, body)


def error_response(message, status_code=400, details=None):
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
