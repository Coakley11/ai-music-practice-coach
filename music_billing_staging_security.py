"""Public-staging policy only; no credentials, provider writes or production defaults."""
import base64
from collections import deque
import json
import math
from threading import Lock
import time
from uuid import UUID

import requests

ALLOWLIST_ENV = 'MUSIC_BILLING_STAGING_ALLOWED_USERS'
ORIGIN = 'https://smpyutzfktjgpdibdbqb.supabase.co'
PUBLIC_BASE = 'https://music-practice-coach-billing-stage.streamlit.app'
EMAILS = frozenset({'music-billing-test-a@example.invalid', 'music-billing-test-b@example.invalid'})


class AccessDenied(ValueError):
    pass


def parse_allowed_users(raw):
    """Require exactly A/B -> distinct canonical UUIDs; never infer IDs from email."""
    try:
        def unique_object(pairs):
            result = dict(pairs)
            if len(result) != len(pairs):
                raise ValueError()
            return result
        users = json.loads(raw, object_pairs_hook=unique_object)
        if not isinstance(users, dict) or len(users) != 2:
            raise ValueError()
        if set(users) != EMAILS or len(set(users.values())) != 2:
            raise ValueError()
        for value in users.values():
            parsed = UUID(value)
            if str(parsed) != value or parsed.int == 0:
                raise ValueError()
        return users
    except (TypeError, ValueError, AttributeError):
        raise AccessDenied('Approved staging identities are not configured.') from None


def token_subject(token, users):
    try:
        if not isinstance(token, str) or len(token) > 8192 or len(token.split('.')) != 3:
            raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(token.split('.')[1] + '=='))
        uid = str(UUID(payload['sub']))
        expiry = float(payload['exp'])
        if (uid not in users.values() or payload['iss'] != ORIGIN + '/auth/v1'
                or payload['role'] != 'authenticated' or payload.get('aud') != 'authenticated'
                or payload.get('is_anonymous', False) is not False
                or not math.isfinite(expiry) or expiry <= time.time()):
            raise ValueError()
        return uid
    except (TypeError, ValueError, KeyError, AttributeError):
        raise AccessDenied('Approved staging sign-in required.') from None


def require_user(user, uid, users):
    if (not isinstance(user, dict) or user.get('id') != uid
            or user.get('is_anonymous', False) is not False
            or users.get(user.get('email')) != uid):
        raise AccessDenied('Approved staging sign-in required.')
    return user


def verify_token(token, users, anon_key):
    uid = token_subject(token, users)  # Claims are a guard, never authenticity proof.
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(ORIGIN + '/auth/v1/user',
                headers={'apikey': anon_key, 'Authorization': 'Bearer ' + token},
                timeout=10, allow_redirects=False)
        if response.status_code != 200:
            raise AccessDenied('Approved staging sign-in required.')
        return require_user(response.json(), uid, users)
    except (requests.RequestException, ValueError, TypeError):
        raise AccessDenied('Approved staging sign-in required.') from None


class WindowLimit:
    """Bounded process-wide budget. Fixed keys only; never stores tokens or IPs."""
    def __init__(self):
        self.buckets = {}
        self.lock = Lock()

    def take(self, key, limit, seconds=60):
        now = time.monotonic()
        with self.lock:
            bucket = self.buckets.setdefault(key, deque())
            while bucket and bucket[0] <= now - seconds:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


FRONTEND_LIMIT = WindowLimit()
ACTION_LIMIT = WindowLimit()
