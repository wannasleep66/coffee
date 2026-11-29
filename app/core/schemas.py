from pydantic import BaseModel


class ErrorSchema(BaseModel):
    code: str


class FormValidationIssueSchema(BaseModel):
    loc: list[str | int]
    msg: str
    type: str


class FormValidationErrorSchema(BaseModel):
    detail: list[FormValidationIssueSchema]
