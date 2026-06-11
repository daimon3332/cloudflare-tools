from typing import Literal
from pydantic import BaseModel, Field

QuotaValue = int | Literal["all"]

class Rule(BaseModel):
    id: str
    name: str
    regions: list[str] = Field(default_factory=list)
    quota: dict[str, QuotaValue] = Field(default_factory=dict)

class RulesFile(BaseModel):
    version: int = 1
    active: str
    rules: list[Rule]

class ScanRequest(BaseModel):
    ip_version: Literal[4, 6] = 4
    ports: list[int] = Field(default_factory=lambda: [443])
    regions: list[str] = Field(default_factory=list)
    rule_id: str | None = None
    scan_count: int | None = Field(None, ge=1, le=200000)
    workers: int = Field(200, ge=1, le=1000)
    latency_limit: int = Field(220, ge=1, le=10000)
    speed_test: bool = False
    speed_count: int = Field(10, ge=1, le=1000)

class ResultActionRequest(BaseModel):
    scope: Literal["all", "rule", "regions"] = "all"
    rule_id: str | None = None
    regions: list[str] = Field(default_factory=list)
    limit: int | None = Field(None, ge=1, le=100000)
    speed_limit: float = Field(0, ge=0)

class ScanResult(BaseModel):
    ip: str
    port: int
    latency: float
    iata_code: str
    region: str
    download_speed: float | None = None
    test_type: str = "仅延迟"
    scan_time: str

class TaskStatus(BaseModel):
    id: str
    state: str
    current: int = 0
    total: int = 0
    available: int = 0
    speed: float = 0
    message: str = ""
