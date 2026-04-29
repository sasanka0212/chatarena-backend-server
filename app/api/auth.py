from fastapi import APIRouter, HTTPException, Depends
from google.oauth2 import id_token
from google.auth.transport import requests
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db   # 🔥 adjust if needed
from app.models.user import User
from app.models.user_response import UserResponse       # 🔥 adjust path
from app.core.security import create_access_token  # 🔥 this file
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

#GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_ID
GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_ID

@router.post("/google")
async def google_login(payload: dict, db: AsyncSession = Depends(get_db)):
    token = payload.get("id_token")

    if not token:
        raise HTTPException(status_code=400, detail="Missing id_token")

    try:
        idinfo = id_token.verify_oauth2_token(
            token,
            requests.Request(),
            GOOGLE_CLIENT_ID
        )

        # to be removed later
        print("DECODED AUD:", idinfo.get("aud"))
        print("EXPECTED:", GOOGLE_CLIENT_ID)

        email = idinfo["email"]
        name = idinfo["name"]
        picture = idinfo["picture"]
        google_id = idinfo["sub"]

    except Exception as e:
        print("Error:", str(e))
        raise HTTPException(status_code=401, detail="Invalid Google token")

    # 🔹 find or create user
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if not user:
        user = User(
            email=email,
            name=name,
            picture=picture,
            google_id=google_id
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)
    
    else:
        user.name = name
        user.picture = picture
        await db.commit()

    # 🔥 generate YOUR JWT
    jwt_token = create_access_token({"sub": str(user.id)})

    return {"access_token": jwt_token}

async def get_user_details(db: AsyncSession, user_id: str):
    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()

    return user

from app.core.security import get_current_user

@router.get("/user")
async def get_me(
    db: AsyncSession = Depends(get_db),
    user_id: str = Depends(get_current_user)
):
    user = await get_user_details(db, user_id)

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserResponse(
        id=str(user.id),
        email=user.email,
        name=user.name,
        picture=user.picture,
        google_id=user.google_id
    )