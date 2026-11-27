from fastapi import HTTPException


def in_use(message: str, count: int):
    """Refuse a delete that would break other records. The admin panel shows
    `message` and offers to repeat the delete with ?force=true."""
    raise HTTPException(status_code=409, detail={"message": message, "count": count, "needs_force": True})
