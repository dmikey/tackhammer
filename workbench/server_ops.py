"""A shared small model advises diagnosis only. It cannot grant execution."""
import re
from specialists import predict

ADVICE={
    'bind':'Compare the actual listener address and port with HOST and PORT. Check IPv4 versus IPv6 inside the guest.',
    'busy':'Check which process owns the port. Prefer a free port and never terminate unrelated processes.',
    'build':'Inspect the first compiler error, manifest, lockfile and offline dependency cache. Rebuild before probing HTTP.',
    'http':'Inspect status, route, content type and response body. Verify the expected page, not just an open socket.',
    'health':'Check startup logs and use a bounded readiness probe. Distinguish slow startup from a hung handler.',
    'stop':'Drain requests, close the listener and verify shutdown of the owned process before restarting.'}

def guidance(prompt,loader,home):
    if not re.search(r'(?i)\b(?:localhost|server|listener|eaddrinuse|127\.0\.0\.1|webserver|devops|http|port|health ?check)\b',prompt):return ''
    category=predict('server-ops','Server diagnosis: '+prompt[:220],loader,home)
    return ADVICE.get(category,'')
