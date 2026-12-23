"""Pydantic-схемы запросов и ответов API."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

ItemName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
ItemDescription = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=1000)
]


class ItemCreate(BaseModel):
    name: ItemName
    description: ItemDescription = ""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Новая запись",
                    "description": "Создана через POST /items",
                }
            ]
        }
    )


class Item(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    created_at: datetime
