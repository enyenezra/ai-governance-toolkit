"""Bound inbound API request bodies before the application parses them."""

from starlette.responses import JSONResponse

MAX_REQUEST_BYTES = 1024 * 1024


class RequestBodyLimitMiddleware:
    """Cap HTTP bodies, including streamed requests without Content-Length."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        advertised = headers.get(b"content-length")
        if advertised is not None:
            try:
                if int(advertised) > MAX_REQUEST_BYTES:
                    await self._reject(scope, receive, send)
                    return
            except ValueError:
                pass

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_REQUEST_BYTES:
                await self._reject(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(scope, receive, send):
        await JSONResponse(
            {"detail": f"Request body exceeds the {MAX_REQUEST_BYTES}-byte limit."},
            status_code=413,
            headers={
                "Cache-Control": "no-store",
                "Connection": "close",
                "X-Content-Type-Options": "nosniff",
            },
        )(scope, receive, send)
