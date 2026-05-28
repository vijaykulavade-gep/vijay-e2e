from dataclasses import dataclass
from typing import Callable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.config import Settings, get_settings

bearer_scheme = HTTPBearer()


@dataclass
class CurrentUser:
    sub: str
    roles: list[str]
    supplier_id: Optional[str] = None
    name: str = ""
    email: str = ""

    def has_role(self, *roles: str) -> bool:
        return any(r in self.roles for r in roles)

    def is_buyer(self) -> bool:
        return self.has_role("buyer")

    def is_supplier(self) -> bool:
        return self.has_role("supplier")

    def is_admin(self) -> bool:
        return self.has_role("admin")


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.jwt_public_key,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"verify_aud": False},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    sub: Optional[str] = payload.get("sub")
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing required 'sub' claim",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return CurrentUser(
        sub=sub,
        roles=payload.get("roles", []),
        supplier_id=payload.get("supplier_id"),
        name=payload.get("name", ""),
        email=payload.get("email", ""),
    )


def get_bearer_token(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> str:
    """Extract the raw JWT string — used to forward the token to Service A."""
    return credentials.credentials


def require_role(*allowed_roles: str) -> Callable[..., CurrentUser]:
    """Dependency factory — raises 403 if the authenticated user does not
    hold at least one of the specified roles."""

    def role_checker(
        current_user: CurrentUser = Depends(get_current_user),
    ) -> CurrentUser:
        if not current_user.has_role(*allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access requires one of roles: {list(allowed_roles)}",
            )
        return current_user

    return role_checker
