from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Requirement(Strict):
    id: str = Field(pattern=r"^R[0-9]+$")
    kind: Literal["actor", "entity", "operation", "rule"]
    description: str = Field(min_length=3, max_length=2000)
    source: str = Field(max_length=2000)
    scenarios: list[str] = Field(default_factory=list, max_length=8)


class Question(Strict):
    id: str = Field(pattern=r"^Q[0-9]+$")
    question: str = Field(min_length=3, max_length=1000)
    answer: str = Field(default="", max_length=2000)
    blocking: bool = True


class Assumption(Strict):
    id: str = Field(pattern=r"^A[0-9]+$")
    description: str = Field(min_length=3, max_length=1000)
    status: Literal["pending", "accepted", "rejected"] = "pending"


class RequirementsDraft(Strict):
    title: str = Field(min_length=3, max_length=120)
    summary: str = Field(min_length=3, max_length=3000)
    requirements: list[Requirement] = Field(min_length=1, max_length=40)
    questions: list[Question] = Field(default_factory=list, max_length=5)
    assumptions: list[Assumption] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def unique_ids(self):
        for items in (self.requirements, self.questions, self.assumptions):
            ids = [item.id for item in items]
            if len(ids) != len(set(ids)):
                raise ValueError("IDs must be unique within each collection")
        return self


class DesignField(Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,49}$")
    type: Literal["string", "integer", "number", "boolean"]
    description: str = Field(max_length=1000)
    required: bool = True
    example: str = Field(max_length=500)


class Entity(Strict):
    name: str = Field(pattern=r"^[A-Z][A-Za-z0-9]{0,49}$")
    fields: list[DesignField] = Field(min_length=1, max_length=20)


class Operation(Strict):
    method: Literal["get", "post", "patch", "delete"]
    path: str = Field(pattern=r"^/[a-z][a-z0-9/-]*(?:/\{[a-z][a-z0-9_]*\})?$")
    summary: str = Field(min_length=3, max_length=150)
    description: str = Field(min_length=3, max_length=2000)
    entity: str
    requirement_ids: list[str] = Field(min_length=1, max_length=40)
    request_fields: list[str] = Field(default_factory=list, max_length=20)
    success_status: Literal[200, 201, 204] = 200


class ApiDesign(Strict):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=3, max_length=3000)
    entities: list[Entity] = Field(min_length=1, max_length=10)
    operations: list[Operation] = Field(min_length=1, max_length=25)


class CreateProject(Strict):
    brief: str = Field(min_length=20, max_length=12000)
    mode: Literal["sample", "gemini"] = "sample"
    sample: Literal["rental", "appointments", "inventory"] = "rental"


class SaveDraft(Strict):
    revision: int = Field(ge=0)
    draft: RequirementsDraft


class Revision(Strict):
    revision: int = Field(ge=0)


class Generate(Strict):
    requirements_version: int = Field(ge=1)


class Activate(Strict):
    version: int = Field(ge=1)
