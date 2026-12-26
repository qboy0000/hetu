from pydantic import BaseModel, Field

class UserResponse(BaseModel):
    id: int
    username: str
    email: str | None = None


class LoginResponse(BaseModel):
    token: str = Field(..., description="description: user credential")


class LogoutResponse(BaseModel):
    msg: str
