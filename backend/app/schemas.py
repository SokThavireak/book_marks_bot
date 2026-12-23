from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

MAX_ID = 2**63 - 1
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Url = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Token(Input):
    token: str = Field(min_length=1, max_length=128)


class TelegramAuth(Input):
    init_data: str = Field(min_length=1, max_length=4096)


class PasswordLogin(Input):
    username: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z0-9_]{3,32}$")]
    password: str = Field(min_length=1, max_length=128)


class PasswordSetup(PasswordLogin):
    token: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class BookmarkPatch(Input):
    url: Url | None = None
    title: str | None = Field(default=None, max_length=512)
    # Updates also accept an existing longer note produced by appending a video
    # summary. The service checks the limit against the stored bookmark.
    description: str | None = None
    category_id: int | None = Field(default=None, gt=0, le=MAX_ID)
    is_favorite: bool | None = None
    tags: list[Name] | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def reject_null_values(self):
        for name in ("url", "tags", "is_favorite"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} requires a value")
        return self


class BookmarkCreate(BookmarkPatch):
    url: Url
    description: str | None = Field(default=None, max_length=4096)


class TagCreate(Input):
    name: Name


class CategoryPatch(Input):
    name: Name | None = None
    parent_name: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    keywords: str | None = Field(default=None, max_length=500)
    color: str | None = Field(default=None, pattern=r"^#[a-fA-F0-9]{6}$")
    icon: str | None = Field(default=None, pattern=r"^[a-zA-Z][a-zA-Z0-9-]{0,39}$")

    @model_validator(mode="after")
    def reject_null_values(self):
        if any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Category fields require a value")
        return self


class CategoryCreate(CategoryPatch):
    name: Name


class ShareLookup(BaseModel):
    token: str = Field(min_length=16, max_length=128)
