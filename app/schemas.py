"""The structured answers each agent must give. The model's replies are validated against these."""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class Requirements(BaseModel):
    project_name: str = Field(description="Short human-friendly name")
    summary: str
    features: list[str]
    acceptance_criteria: list[str] = Field(description="Specific, testable statements")
    assumptions: list[str] = Field(description="Decisions made where the request was unclear")


class Task(BaseModel):
    title: str
    description: str


class TaskPlan(BaseModel):
    tasks: list[Task] = Field(description="Between 2 and 6 ordered development tasks")


class PlannedFile(BaseModel):
    path: str
    purpose: str


class Architecture(BaseModel):
    overview: str
    tech_stack: list[str]
    files: list[PlannedFile]
    data_model: list[str] = Field(description="One line per table or entity")
    endpoints: list[str] = Field(description="One line per API route or page")


class CodeFile(BaseModel):
    path: str = Field(description="Relative path with forward slashes")
    content: str = Field(description="The complete file content")


class CodeChange(BaseModel):
    summary: str = Field(description="One or two sentences on what changed and why")
    files: list[CodeFile] = Field(description="Only new or changed files, each complete")
    delete: list[str] = Field(description="Paths to remove, usually empty")


class ReviewIssue(BaseModel):
    severity: Literal["high", "medium", "low"]
    file: str
    problem: str
    suggestion: str


class Review(BaseModel):
    summary: str
    issues: list[ReviewIssue]


class Docs(BaseModel):
    readme: str = Field(description="README.md in Markdown: features, setup, usage, tests")
    technical: str = Field(description="Technical documentation in Markdown")
    report: str = Field(description="Short final report for the person approving the work")


class TestResult(BaseModel):
    __test__ = False  # not a pytest class
    passed: bool
    output: str


# --- What the website sends to the API ---
class NewProject(BaseModel):
    requirement: str = Field(min_length=10, max_length=20000)


class Decision(BaseModel):
    approved: bool
    feedback: str = Field(default="", max_length=10000)


class SignInDetails(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class NewAccount(SignInDetails):
    name: str = Field(min_length=1, max_length=60, pattern=r"\S")
    password: str = Field(min_length=8, max_length=128)
