"""Typed records passed between stages. Each stage reads and writes these as JSON."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "parsing", "completion", "help-formatting", "parameter-types", "error-output",
    "context-and-state", "decorators", "terminal-io", "env-and-config", "introspection",
    "testing-utils",
]


class Candidate(BaseModel):
    id: str = Field(description="short lowercase slug with dashes")
    title: str
    category: Category
    modules: list[str] = Field(description="files under src/click the change touches, e.g. core.py")
    api_area: str = Field(description="the main public class or function area, e.g. Option")
    user_need: str = Field(description="one sentence: who needs it and why")
    behaviour: str = Field(description="what changes, 2 to 4 sentences, no code")
    issue_refs: list[int] = Field(description="click issue numbers it comes from, or empty")
    new_symbols: list[str] = Field(description="public names the change adds, e.g. Duration")
    levers: list[str] = Field(description="difficulty levers it uses (see prompt)")
    demand: int = Field(description="1 to 5, real user demand")
    realism: int = Field(description="1 to 5, would a click user ask for it")
    testability: int = Field(description="1 to 5, testable with CliRunner and no terminal")
    difficulty: int = Field(description="1 to 5, how hard for a coding agent")
    not_upstream_note: str = Field(description="why you believe click main does not have it")


class Ideas(BaseModel):
    candidates: list[Candidate]


class Requirement(BaseModel):
    id: str = Field(description="R1, R2, ...")
    text: str = Field(description="one atomic behaviour the tests may check")


class SpecDoc(BaseModel):
    title: str
    instruction_md: str = Field(description="the full text of instruction.md")
    requirements: list[Requirement]
    public_names: list[str] = Field(description="every new public name the text states")
    quoted_strings: list[str] = Field(description="exact message texts the text quotes")


class TestDoc(BaseModel):
    code: str = Field(description="complete content of the pytest file")
    notes: str = Field(description="one line: what the file covers")


class Breaker(BaseModel):
    name: str = Field(description="short slug")
    violates: str = Field(description="the one requirement this wrong version breaks (R-id)")
    description: str = Field(description="what the wrong version does differently, one sentence")
    file: str = Field(description="path under src/click, e.g. src/click/core.py")
    old: str = Field(description="exact text in the patched file to replace; must occur once")
    new: str = Field(description="replacement text")


class Breakers(BaseModel):
    breakers: list[Breaker]


class JudgeVerdict(BaseModel):
    overspecification: int = Field(description="1 to 4: tests assert things the spec does not say")
    underspecification: int = Field(description="1 to 4: spec leaves open what tests depend on")
    uncovered_requirements: list[str] = Field(description="requirement ids with no test")
    open_tests: list[str] = Field(description="test names that rely on unstated behaviour")
    reasoning: str


class Adjudication(BaseModel):
    blame: Literal["test", "patch", "spec"]
    reasoning: str
    fix: str = Field(description="what to change, one or two sentences")


class UpstreamCheck(BaseModel):
    exists: Literal["yes", "partial", "no"]
    evidence_quote: str = Field(description="one line copied from the source that implements it, or empty")
    reasoning: str


class SurvivorVerdict(BaseModel):
    index: int
    verdict: Literal["equivalent", "stated", "unstated"]
    behaviour: str


class SurvivorTriage(BaseModel):
    items: list[SurvivorVerdict]


class TriageVerdict(BaseModel):
    verdict: Literal["fair_failure", "spec_gap", "test_problem", "unclear"]
    reasoning: str
