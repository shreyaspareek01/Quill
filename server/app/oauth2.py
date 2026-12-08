import threading
import time

from sqlalchemy.orm import Session
from . import schemas,database,models
from datetime import datetime,timedelta
from jose import JWTError,jwt
from .config import settings
from fastapi import Depends,status
from fastapi.exceptions import HTTPException
from fastapi.security import OAuth2PasswordBearer

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)

SECRET_KEY = settings.jwt_secret_key
ALGORITHM = settings.algorithm
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes

# get_current_user is called on every authenticated request and previously ran a
# SELECT per call. A short-lived per-process cache removes that repeated read
# while keeping permission/profile changes visible within seconds.
_AUTH_CACHE_TTL_SECONDS = 30.0
_AUTH_CACHE_MAX_ENTRIES = 4096
_user_cache: dict[int, tuple[models.User, float]] = {}
_user_cache_lock = threading.Lock()


def invalidate_user_cache(user_id: int) -> None:
    with _user_cache_lock:
        _user_cache.pop(user_id, None)


def _get_cached_user(user_id: int) -> models.User | None:
    now = time.monotonic()
    with _user_cache_lock:
        cached = _user_cache.get(user_id)
        if cached is None:
            return None
        user, expires_at = cached
        if expires_at <= now:
            _user_cache.pop(user_id, None)
            return None
        return user


def _cache_user(user: models.User) -> None:
    now = time.monotonic()
    with _user_cache_lock:
        if len(_user_cache) >= _AUTH_CACHE_MAX_ENTRIES:
            expired = [uid for uid, (_, exp) in _user_cache.items() if exp <= now]
            for uid in expired:
                _user_cache.pop(uid, None)
            if len(_user_cache) >= _AUTH_CACHE_MAX_ENTRIES:
                _user_cache.clear()
        _user_cache[user.id] = (user, now + _AUTH_CACHE_TTL_SECONDS)


def _load_user(db: Session, user_id: int) -> models.User | None:
    cached = _get_cached_user(user_id)
    if cached is not None:
        return cached
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if user is not None:
        _cache_user(user)
    return user

def create_access_token(data:dict):
    to_encode=data.copy()  
    expire = datetime.utcnow() +  timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp":expire})
    encoded_jwt = jwt.encode(to_encode,SECRET_KEY,algorithm=ALGORITHM)
    return encoded_jwt

def verify_access_token(token:str,credentials_exception):
    try:
        payload = jwt.decode(token,SECRET_KEY,algorithms=[ALGORITHM])
        id = payload.get("user_id")

        if id is None:
            raise credentials_exception
        
        token_data = schemas.TokenData(id=id)
    except JWTError:
        raise credentials_exception
    return token_data

def get_current_user(token:str = Depends(oauth2_scheme),db: Session=Depends(database.get_db)):
    credentials_exception = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail=f"Could not validate credentials!",headers={"WWW-Authenticate":"Bearer"})
    token_data = verify_access_token(token,credentials_exception)
    user = _load_user(db, token_data.id)
    if user is None:
        raise credentials_exception
    return user

def get_optional_user(token:str = Depends(oauth2_scheme_optional),db: Session=Depends(database.get_db)):
    if token is None:
        return None
    try:
        token_data = verify_access_token(token, HTTPException(status_code=status.HTTP_401_UNAUTHORIZED))
    except (HTTPException, ValueError):
        # An invalid/expired optional token is treated as anonymous rather than
        # breaking a public endpoint. Unexpected errors are not swallowed.
        return None
    if token_data is None or token_data.id is None:
        return None
    return _load_user(db, token_data.id)