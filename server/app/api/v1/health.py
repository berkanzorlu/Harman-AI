from fastapi import APIRouter

router = APIRouter()


@router.get("/", summary="Service health probe")
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
