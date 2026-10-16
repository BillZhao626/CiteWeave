"""Observe successful raw HTTP response-body bytes without changing Provider parsing."""

import hashlib
import os
from uuid import uuid4

import httpx


class RecordingStream(httpx.AsyncByteStream):
    def __init__(self, stream, store, name, metadata):
        self.stream, self.store, self.name, self.metadata = stream, store, name, metadata
        self.digest, self.size = hashlib.sha256(), 0
        self.file = (store.root / (name + ".bin")).open("xb")
        self.complete, self.closed = False, False

    async def __aiter__(self):
        async for chunk in self.stream:
            self.size += len(chunk)
            if self.size > 8 * 1024 * 1024:
                raise ValueError("pilot_raw_response_byte_limit")
            self.file.write(chunk)
            self.digest.update(chunk)
            yield chunk
        self.complete = True

    async def aclose(self):
        if self.closed:
            return
        self.closed = True
        try:
            await self.stream.aclose()
        finally:
            self.file.flush()
            os.fsync(self.file.fileno())
            self.file.close()
            self.store.write(
                self.name,
                dict(
                    **self.metadata,
                    file=self.name + ".bin",
                    bytes=self.size,
                    sha256=self.digest.hexdigest(),
                    body_complete=self.complete,
                    kind="RAW_HTTP_RESPONSE_BODY_NO_HEADERS",
                    headers_retained=False,
                ),
            )


class RecordingTransport(httpx.AsyncBaseTransport):
    def __init__(self, store, delegate=None):
        self.store = store
        self.delegate = delegate or httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request):
        response = await self.delegate.handle_async_request(request)
        metadata = dict(
            request_sha256=hashlib.sha256(request.content).hexdigest(),
            http_status=response.status_code,
            content_type=response.headers.get("content-type"),
            content_encoding=response.headers.get("content-encoding"),
        )
        name = "response-wire-" + uuid4().hex
        if response.status_code == 200:
            response.stream = RecordingStream(response.stream, self.store, name, metadata)
        else:
            self.store.write(
                name,
                dict(
                    **metadata,
                    file=None,
                    body_complete=False,
                    reason="provider_error_body_not_captured_or_exposed",
                ),
            )
        return response

    async def aclose(self):
        await self.delegate.aclose()
