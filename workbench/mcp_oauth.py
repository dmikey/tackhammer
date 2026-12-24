"""Per-resource OAuth state, visible only to the dedicated MCP worker."""
import ctypes as c
import hashlib
import json
from mcp.client.auth import OAuthClientProvider
from mcp.shared.auth import (OAuthToken, OAuthClientInformationFull, OAuthMetadata,
                             ProtectedResourceMetadata)


class VaultError(Exception):
    pass


class Keychain:
    """Use Security.framework directly. No command-line secrets or disk fallback."""
    service = b'com.radninja.editlab.mcp.oauth.v1'

    def __init__(self, url):
        self.account = hashlib.sha256(url.encode()).hexdigest().encode()

    def access(self, operation, value=None):
        lib = c.CDLL('/System/Library/Frameworks/Security.framework/Security')
        cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        item, data, size = c.c_void_p(), c.c_void_p(), c.c_uint32()
        key = (None, len(self.service), self.service, len(self.account), self.account)
        try:
            status = lib.SecKeychainFindGenericPassword(*key,c.byref(size),c.byref(data),c.byref(item))
            if status not in (0,-25300):
                raise VaultError(status)
            if operation == 'read':
                return json.loads(c.string_at(data,size.value)) if not status else {}
            if operation == 'delete':
                if not status:
                    status = lib.SecKeychainItemDelete(item)
                if status == -25300:
                    return
            elif operation == 'write':
                raw = json.dumps(value,separators=(',',':')).encode()
                if status:
                    status = lib.SecKeychainAddGenericPassword(*key,len(raw),raw,None)
                else:
                    status = lib.SecKeychainItemModifyAttributesAndData(item,None,len(raw),raw)
            else:
                raise ValueError('Invalid Keychain operation')
            if status:
                raise VaultError(status)
        finally:
            if data.value:
                lib.SecKeychainItemFreeContent(None,data)
            if item.value:
                cf.CFRelease(item)


class Credentials:
    def __init__(self, vault=None):
        self.vault = vault
        self.record = vault.access('read') if vault else {}
        self.port = self.record.get('port',0)
        self.context = None

    async def get_tokens(self):
        if self.record.get('tokens'):
            return OAuthToken.model_validate(self.record['tokens'])

    async def get_client_info(self):
        if self.record.get('client'):
            return OAuthClientInformationFull.model_validate(self.record['client'])

    async def set_client_info(self, info):
        # Commit registration and tokens together after a successful exchange.
        self.record = dict(client=info.model_dump(mode='json',exclude_none=True))

    async def set_tokens(self, tokens):
        ctx = self.context
        self.record.update(tokens=tokens.model_dump(mode='json',exclude_none=True),
                           expires=ctx.token_expiry_time, port=self.port,
                           issuer=ctx.auth_server_url)
        for key, obj in [('oauth',ctx.oauth_metadata),('resource',ctx.protected_resource_metadata)]:
            self.record[key] = obj.model_dump(mode='json',exclude_none=True) if obj else None
        if self.vault:
            self.vault.access('write', self.record)

    def invalidate(self):
        self.record.pop('tokens',None)
        if self.vault:
            self.vault.access('delete')


class PersistentOAuth(OAuthClientProvider):
    async def _initialize(self):
        store = self.context.storage
        store.context = self.context
        await super()._initialize()
        record = store.record
        if record.get('oauth'):
            self.context.oauth_metadata = OAuthMetadata.model_validate(record['oauth'])
        if record.get('resource'):
            self.context.protected_resource_metadata = ProtectedResourceMetadata.model_validate(record['resource'])
            await self._validate_resource_match(self.context.protected_resource_metadata)
        self.context.auth_server_url = record.get('issuer')
        self.context.token_expiry_time = record.get('expires')

    async def _handle_refresh_response(self,response):
        if response.status_code == 429 or response.status_code >= 500:
            raise RuntimeError('Authorization service unavailable')
        ok = await super()._handle_refresh_response(response)
        if not ok:
            self.context.storage.invalidate()
        return ok

    async def _auth_flow(self,request):
        # The SDK handles expiry before the request, including refresh rotation.
        # A provider may revoke a token early. Retry only the rejected handshake,
        # never a tools/call that could have had side effects.
        flow = super()._auth_flow(request)
        try:
            pending = await anext(flow)
            refreshed = False
            while True:
                response = yield pending
                if pending is not request:
                    refreshed = True
                method = None
                if pending is request and response.status_code in (401,403) and request.method == 'POST':
                    payload=json.loads(request.content)
                    method=payload.get('method') if isinstance(payload,dict) else None
                    if method=='tools/call':
                        raise PermissionError('Authorization changed during tool execution')
                if (not refreshed and pending is request and response.status_code == 401
                        and self.context.can_refresh_token() and request.method == 'POST'
                        and method in ('initialize','server/discover','tools/list')):
                    refreshed = True
                    renewal = yield await self._refresh_token()
                    if await self._handle_refresh_response(renewal):
                        self._add_auth_header(request)
                        response = yield request
                try:
                    pending = await flow.asend(response)
                except StopAsyncIteration:
                    return
        finally:
            await flow.aclose()
