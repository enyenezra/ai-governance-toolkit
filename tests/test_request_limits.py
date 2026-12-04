import asyncio

from fastapi.testclient import TestClient

from aigovkit.request_limits import MAX_REQUEST_BYTES, RequestBodyLimitMiddleware
from main import app


def run_middleware(chunks, headers=()):
    received = []
    responses = []

    async def application(scope, receive, send):
        received.append(await receive())
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def exercise():
        scope = {
            "type": "http",
            "path": "/v1/example",
            "method": "POST",
            "headers": list(headers),
        }
        messages = list(chunks)

        async def receive():
            return messages.pop(0)

        async def send(message):
            responses.append(message)

        await RequestBodyLimitMiddleware(application)(scope, receive, send)

    asyncio.run(exercise())
    return received, responses


def test_api_rejects_an_oversized_body_before_authentication():
    client = TestClient(app)
    for path in ("/v1/systems", "/assessments"):
        response = client.post(
            path,
            content=b"x" * (MAX_REQUEST_BYTES + 1),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413, path
        assert response.json() == {
            "detail": f"Request body exceeds the {MAX_REQUEST_BYTES}-byte limit."
        }
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["connection"] == "close"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_streamed_body_without_content_length_is_capped():
    received, responses = run_middleware(
        [
            {
                "type": "http.request",
                "body": b"a" * (MAX_REQUEST_BYTES // 2),
                "more_body": True,
            },
            {
                "type": "http.request",
                "body": b"b" * (MAX_REQUEST_BYTES // 2 + 1),
                "more_body": False,
            },
        ]
    )
    assert received == []
    assert responses[0]["status"] == 413


def test_body_at_the_limit_is_replayed_to_the_app():
    body = b"a" * MAX_REQUEST_BYTES
    received, responses = run_middleware(
        [
            {"type": "http.request", "body": body[:4096], "more_body": True},
            {"type": "http.request", "body": body[4096:], "more_body": False},
        ]
    )
    assert received == [{"type": "http.request", "body": body, "more_body": False}]
    assert responses[0]["status"] == 204
