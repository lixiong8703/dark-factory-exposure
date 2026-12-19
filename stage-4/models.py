from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict, Any
from datetime import datetime
from enum import Enum


class Ecosystem(str, Enum):
    plain = "plain"
    wren = "wren"
    heron = "heron"
    crane = "crane"


class ReleaseSuffix(str, Enum):
    a = "a"
    b = "b"
    rc = "rc"
    post = "post"
    dev = "dev"


class Yank(BaseModel):
    id: Optional[int] = None
    ecosystem: Ecosystem
    package: str
    version: str
    day: int
    created_at: Optional[datetime] = None


class Freeze(BaseModel):
    id: Optional[int] = None
    deployment_id: str
    from_day: int
    until_day: int
    day: int
    created_at: Optional[datetime] = None


class UserRole(str, Enum):
    feed = "feed"
    scanner = "scanner"
    team = "team"
    ops = "ops"


class AdvisorySeverity(str, Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class ExploitedStatus(str, Enum):
    not_exploited = "not_exploited"
    exploited = "exploited"
    in_wild = "in_wild"


class Team(BaseModel):
    id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @validator('name')
    def validate_name(cls, v):
        if not v.strip():
            raise ValueError('Team name cannot be empty')
        return v.strip()


class Deployment(BaseModel):
    id: Optional[int] = None
    team_id: int
    name: str = Field(..., min_length=1, max_length=100)
    version: str = Field(..., pattern=r'^[a-zA-Z0-9\-_.+]+$')
    packages: List[Dict[str, Any]] = Field(..., min_items=1)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @validator('packages')
    def validate_packages(cls, v):
        if not v:
            raise ValueError('Packages list cannot be empty')
        for pkg in v:
            if 'name' not in pkg or not pkg['name']:
                raise ValueError('Package name is required')
            if 'version' not in pkg or not pkg['version']:
                raise ValueError('Package version is required')
            if 'ecosystem' not in pkg:
                pkg['ecosystem'] = 'plain'  # Default to plain ecosystem
        return v


class Advisory(BaseModel):
    id: Optional[int] = None
    cve_id: str = Field(..., pattern=r'^CVE-\d{4}-\d{4,}$')
    title: str = Field(..., min_length=1, max_length=500)
    severity: AdvisorySeverity
    description: str = Field(..., min_length=1)
    affected_packages: List[Dict[str, Any]] = Field(..., min_items=1)
    published_at: datetime
    exploited_status: ExploitedStatus = ExploitedStatus.not_exploited
    amended_day: Optional[int] = None
    withdrawn_day: Optional[int] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @validator('cve_id')
    def validate_cve_id(cls, v):
        if not v.strip():
            raise ValueError('CVE ID cannot be empty')
        return v.strip()


class Requirement(BaseModel):
    package: str = Field(..., min_length=1)
    range: Dict[str, str] = Field(..., min_items=1, max_items=2)

    @validator('range')
    def validate_range(cls, v):
        if 'introduced' not in v and 'fixed' not in v:
            raise ValueError('Range must contain either "introduced" or "fixed" or both')
        return v


class Release(BaseModel):
    id: Optional[int] = None
    team_id: int
    name: str = Field(..., min_length=1, max_length=100)
    version: str = Field(..., pattern=r'^[a-zA-Z0-9\-_.+]+$')
    description: Optional[str] = Field(None, max_length=1000)
    requires: List[Requirement] = Field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class Exposure(BaseModel):
    id: Optional[int] = None
    deployment_id: int
    advisory_id: int
    package_name: str
    package_version: str
    ecosystem: Ecosystem = Ecosystem.plain
    advisory_severity: AdvisorySeverity
    exploited_status: ExploitedStatus
    risk_score: float = Field(..., ge=0, le=100)
    fix_by: Optional[int] = None
    via: List[str] = Field(default_factory=list)
    accepted_until: Optional[int] = None
    created_at: Optional[datetime] = None


class ScanRequest(BaseModel):
    packages: List[Dict[str, Any]] = Field(..., min_items=1, max_items=1000)
    team_id: Optional[int] = None

    @validator('packages')
    def validate_packages(cls, v):
        for pkg in v:
            if 'ecosystem' not in pkg:
                pkg['ecosystem'] = 'plain'  # Default to plain ecosystem
        return v


class Plan(BaseModel):
    id: Optional[int] = None
    team_id: int
    day: datetime
    total_exposures: int
    open_exposures: int
    overdue_exposures: int
    exploited_open_exposures: int
    risk_score: float = Field(..., ge=0, le=100)
    created_at: Optional[datetime] = None


class Summary(BaseModel):
    day: int
    open_exposures: int
    overdue_exposures: int
    exploited_open_exposures: int
    risk_score: float = Field(..., ge=0, le=100)


class TokenData(BaseModel):
    username: str
    role: UserRole


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AdvisoryAmendment(BaseModel):
    id: Optional[int] = None
    advisory_id: int
    amendment_type: str = Field(..., pattern=r'^(ranges|severity)$')
    old_value: Dict[str, Any]
    new_value: Dict[str, Any]
    created_at: Optional[datetime] = None


class Acceptance(BaseModel):
    id: Optional[int] = None
    deployment_id: str
    advisory_id: int
    day: int
    until: int
    accepted_until: Optional[int] = None
    created_at: Optional[datetime] = None


class HealthResponse(BaseModel):
    status: str = "healthy"
    timestamp: datetime
    version: str = "1.0.0"