"""Items API — точка входа, читающая и записывающая данные в PostgreSQL."""

from contextlib import asynccontextmanager
from typing import Annotated

import psycopg
from fastapi import FastAPI, HTTPException, Path, Query, Response, status
from fastapi.responses import JSONResponse

from .database import get_connection, wait_for_database
from .schemas import Item, ItemCreate

ITEM_COLUMNS = "id, name, description, created_at"


@asynccontextmanager
async def lifespan(_: FastAPI):
    wait_for_database()
    yield


app = FastAPI(
    title="Items API",
    description=(
        "Точка входа в двухконтейнерную систему: API на FastAPI, "
        "хранящее данные в PostgreSQL по внутренней сети Docker."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable_handler(_, __) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "База данных недоступна"},
    )


@app.get("/", include_in_schema=False)
def root() -> dict[str, str]:
    return {
        "service": "items-api",
        "docs": "/docs",
        "health": "/health",
        "items": "/items",
    }


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    """Проверяет доступность API и выполнение запроса к БД."""
    try:
        with get_connection() as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="База данных недоступна",
        ) from exc

    return {"status": "ok", "database": "up"}


@app.get("/items", response_model=list[Item], tags=["items"])
def list_items(
    limit: Annotated[int, Query(ge=1, le=100, description="Максимум записей")] = 20,
) -> list[Item]:
    """Возвращает записи из БД, отсортированные по идентификатору."""
    with get_connection() as connection:
        rows = connection.execute(
            f"SELECT {ITEM_COLUMNS} FROM items ORDER BY id LIMIT %s",
            (limit,),
        ).fetchall()
    return rows


@app.get("/items/{item_id}", response_model=Item, tags=["items"])
def get_item(item_id: Annotated[int, Path(gt=0)]) -> Item:
    """Возвращает одну запись по идентификатору или 404."""
    with get_connection() as connection:
        row = connection.execute(
            f"SELECT {ITEM_COLUMNS} FROM items WHERE id = %s",
            (item_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Запись не найдена",
        )
    return row


@app.post(
    "/items",
    response_model=Item,
    status_code=status.HTTP_201_CREATED,
    tags=["items"],
)
def create_item(payload: ItemCreate) -> Item:
    """Создаёт запись в БД и возвращает её с присвоенным идентификатором."""
    with get_connection() as connection:
        row = connection.execute(
            f"""
            INSERT INTO items (name, description)
            VALUES (%s, %s)
            RETURNING {ITEM_COLUMNS}
            """,
            (payload.name, payload.description),
        ).fetchone()
    return row


@app.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["items"],
)
def delete_item(item_id: Annotated[int, Path(gt=0)]) -> Response:
    """Удаляет запись по идентификатору; 404, если записи нет."""
    with get_connection() as connection:
        row = connection.execute(
            "DELETE FROM items WHERE id = %s RETURNING id",
            (item_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Запись не найдена",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
