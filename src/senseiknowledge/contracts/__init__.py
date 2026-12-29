from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Domain = Literal["chess", "xiangqi"]
Language = Literal["en", "vi"]
RequestId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{12,36}$")]
Text = Annotated[str, Field(min_length=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Lookup(Contract):
    request_id: RequestId
    domain: Domain
    language: Language
    query: str = Field(min_length=1, max_length=600)
    top_k: int = Field(default=3, ge=1, le=5)

    @field_validator("query", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class Example(Contract):
    variant: Literal["standard"]
    start_fen: Text
    moves_uci: list[Annotated[str, Field(pattern="^[a-h][1-8][a-h][1-8][qrbn]?$")]] = Field(max_length=40)
    claim: Text


class Hit(Contract):
    chunk_id: Text
    concept_id: Text
    revision: int = Field(gt=0)
    domain: Domain
    language: Language
    title: Text
    text: str = Field(min_length=1, max_length=1200)
    source_id: Text
    attribution: Text
    example: Example | None = None

    @model_validator(mode="after")
    def check_variant(self) -> Self:
        if self.domain != "chess" and "example" in self.model_fields_set:
            raise ValueError("Examples require chess")
        return self


class Result(Contract):
    schema_version: Literal["1.0"]
    request_id: RequestId
    release_id: Text
    strategy: Literal["lexical", "hybrid"]
    status: Literal["ok", "no_match"]
    hits: list[Hit] = Field(max_length=5)

    @model_validator(mode="after")
    def check_hits(self) -> Self:
        if bool(self.hits) != (self.status == "ok"):
            raise ValueError("Inconsistent status")
        if len({h.chunk_id for h in self.hits}) != len(self.hits):
            raise ValueError("Repeated chunk")
        return self

    def check_request(self, request: Lookup) -> None:
        if self.request_id != request.request_id or len(self.hits) > request.top_k:
            raise ValueError("Unexpected response")
        if any((h.domain, h.language) != (request.domain, request.language) for h in self.hits):
            raise ValueError("Unexpected scope")


class Error(Contract):
    code: Literal["unauthorized", "invalid_request", "rate_limited", "not_ready"]


class Failure(Contract):
    error: Error
