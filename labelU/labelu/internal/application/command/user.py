from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

Username = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SignupCommand(BaseModel):
    username: Username = Field(max_length=50)
    email: EmailStr | None = None
    password: str = Field(min_length=6, max_length=18)


class LoginCommand(BaseModel):
    username: Username
    password: str = Field(min_length=6, max_length=18)
