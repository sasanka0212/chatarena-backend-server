from pydantic import BaseModel

class UserResponse(BaseModel):
    id: str
    email: str
    name: str | None
    picture: str | None
    google_id: str | None