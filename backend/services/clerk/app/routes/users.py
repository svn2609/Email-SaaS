# app/routes/users.py
from typing import Any, Dict, Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Body

from app.db.users import createUser, getUser

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/users", tags=["users"])

# ---------- Routes ----------
@router.get("/{user_id}", summary="Get user by id")
async def get_user(
    user_id: str,
):
    user = await getUser(userId=user_id)
    if not user:
        raise _user_not_found(user_id)
    return user


@router.post(
    "/webhook",
    status_code=status.HTTP_201_CREATED,
    summary="Create user",
)
async def create_user(
    data: Dict[str, Any] = Body(...),
):
    logger.info(f"Request Data ::::  - {data['data']['first_name']}")
    logger.info(f"Request Data ::::  - {data['data']['last_name']}")
    logger.info(f"Request Data ::::  - {data['data']['email_addresses']}")

    print("Data received in create_user:", data)

    data = data['data']

    required_fields = ["email_addresses", "first_name", "last_name"]
    missing = [f for f in required_fields if f not in data]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing fields: {', '.join(missing)}",
        )
    # Optional field
    image_url: Optional[str] = data.get("image_url")

    try:
        logger.info("Creating user in database...", {
                "emailAddress": data["email_addresses"][0]['email_address'],
                "firstName": data["first_name"],
                "lastName": data["last_name"],
                "imageUrl": image_url,
                "id": data["id"],
            })
        user = await createUser(data={
                "emailAddress": data["email_addresses"][0]['email_address'],
                "firstName": data["first_name"],
                "lastName": data["last_name"],
                "imageUrl": image_url,
                "id": data["id"],
            })
        return user
    except Exception as e:
        logger.info(f"Error creating user: {str(e)}")
        # e.g. unique constraint on emailAddress
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to create user: {str(e)}",
        )


def _user_not_found(user_id: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"User with id '{user_id}' not found",
    )
