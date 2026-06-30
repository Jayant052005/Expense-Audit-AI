import datetime
from typing import Optional, List
import jwt
from fastapi import HTTPException, Security, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from database.db_manager import get_db_connection, PasswordHasher

SECRET_KEY = "enterprise_secret_key_expense_audit_agent"
ALGORITHM = "HS256"

security = HTTPBearer(auto_error=False)

def create_access_token(username: str, role: str, user_id: int) -> str:
    payload = {
        "sub": username,
        "role": role,
        "id": user_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=24)
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None

def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="Missing or invalid token credentials.")
    
    token = credentials.credentials
    payload = verify_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Authentication token expired or corrupt.")
    
    return {
        "id": payload.get("id"),
        "username": payload.get("sub"),
        "role": payload.get("role")
    }

class RoleChecker:
    def __init__(self, allowed_roles: List[str]):
        self.allowed_roles = allowed_roles

    def __call__(self, current_user: dict = Depends(get_current_user)) -> dict:
        if current_user["role"] not in self.allowed_roles:
            raise HTTPException(
                status_code=403, 
                detail=f"Forbidden. Access restricted. Required roles: {', '.join(self.allowed_roles)}"
            )
        return current_user
