"""Small single-worker public-staging request budget and body boundary."""
import os
import asyncio

from starlette.responses import JSONResponse
from music_billing_staging_security import WindowLimit
from monetization_staging_config import validate_staging_environment


class StagingBoundary:
    def __init__(self, app):
        self.app = app
        self.limits = WindowLimit()

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        path = scope.get('path', '')
        async def respond(status, message):
            response = JSONResponse({'error': message}, status_code=status,
                headers={'Cache-Control':'no-store', **({'Retry-After':'60'} if status == 429 else {})})
            await response(scope, receive, send)
        # Revalidate at request time as well: no missing-policy fallback after startup.
        try:
            validate_staging_environment(os.environ)
        except Exception:
            return await respond(503, 'Staging configuration unavailable')
        if path == '/billing/health' and scope['method'] == 'GET':
            return await self.app(scope, receive, send)
        if path not in {'/billing/checkout', '/billing/portal', '/billing/webhooks/stripe'} or scope['method'] != 'POST':
            return await respond(404, 'Not found')
        webhook = path == '/billing/webhooks/stripe'
        if not self.limits.take('webhook' if webhook else 'session', 120 if webhook else 30):
            return await respond(429, 'Please wait before trying again')
        maximum = 262144 if webhook else 4096
        # Bound actual bytes, including chunked requests; do not trust Content-Length.
        body = bytearray()
        try:
            async with asyncio.timeout(10):
                while True:
                    message = await receive()
                    if message['type'] == 'http.disconnect':
                        return
                    body.extend(message.get('body', b''))
                    if len(body) > maximum:
                        return await respond(413, 'Request too large')
                    if not message.get('more_body', False):
                        break
        except TimeoutError:
            return await respond(408, 'Request timed out')
        async def bounded_receive():
            return {'type':'http.request', 'body':bytes(body), 'more_body':False}
        async def private_send(message):
            if message['type'] == 'http.response.start':
                headers = [(k,v) for k,v in message.get('headers',[]) if k.lower() != b'cache-control']
                message = dict(message, headers=headers + [(b'cache-control',b'no-store')])
            await send(message)
        await self.app(scope, bounded_receive, private_send)
