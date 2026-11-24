import hashlib 
import secrets
import time

import jwt 
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError , VerifyMismatchError

from app.config import settings

ph = PasswordHasher()

DUMMY_HASH = ph.hash("not-a-real-password")

def hash_password(password : str)->str:
    return ph.hash(password)

def verify_password(stored_hash:str , password: str)->bool:
    try:
        return ph.verify(stored_hash , password)
    except(VerifyMismatchError,InvalidHashError):
        return False

def create_access_token(user_id:str , email:str , session_id:str)->str:
    now = int(time.time())
    payload = {
        "sub": user_id,
        "email": email,
        "sid": session_id,
        "role": "authenticated",
        "iat": now,
        "exp": now + settings.access_token_ttl
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=["HS256"])


def decode_access_token(token:str)->dict:
    return jwt.decode(token , settings.jwt_secret , algorithms=["HS256"])


def new_refresh_token()->str:
    return secrets.token_urlsafe(48)

def hash_refresh_token(token:str)->str:
    return hashlib.sha256(token.encode()).hexdigest()