from fastapi import APIRouter, Depends, HTTPException, status, Header
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import json

from database import SessionLocal, TeamDB, DeploymentDB, ReleaseDB, AdvisoryDB, ExposureDB, PlanDB, YankDB, FreezeDB
from models import *
from auth import verify_token, generate_idempotency_key, hash_idempotency_key
from services import AdvisoryService, ExposureService, PlanService, YankService, FreezeService, HistoryService, ReleaseService

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(authorization: str = Header(...), db: Session = Depends(get_db)):
    try:
        # Remove "Bearer " prefix from authorization header
        token = authorization.replace("Bearer ", "")
        token_data = verify_token(token)
        return {"username": token_data["username"], "role": token_data["role"]}
    except:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def check_role(user: dict, required_roles: List[str]):
    if user["role"] not in required_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient permissions"
        )


@router.get("/teams", response_model=List[Team])
async def get_teams(
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    teams = db.query(TeamDB).offset(skip).limit(limit).all()
    return [Team(
        id=team.id,
        name=team.name,
        description=team.description,
        created_at=team.created_at,
        updated_at=team.updated_at
    ) for team in teams]


@router.post("/teams", response_model=Team)
async def create_team(
    team: Team,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["team", "ops"])
    
    db_team = TeamDB(
        name=team.name,
        description=team.description
    )
    db.add(db_team)
    db.commit()
    db.refresh(db_team)
    
    return Team(
        id=db_team.id,
        name=db_team.name,
        description=db_team.description,
        created_at=db_team.created_at,
        updated_at=db_team.updated_at
    )


@router.get("/deployments", response_model=List[Deployment])
async def get_deployments(
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    deployments = db.query(DeploymentDB).offset(skip).limit(limit).all()
    return [Deployment(
        id=deployment.id,
        team_id=deployment.team_id,
        name=deployment.name,
        version=deployment.version,
        packages=json.loads(deployment.packages),
        created_at=deployment.created_at,
        updated_at=deployment.updated_at
    ) for deployment in deployments]


@router.post("/deployments", response_model=Deployment)
async def create_deployment(
    deployment: Deployment,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["team", "ops"])
    
    db_deployment = DeploymentDB(
        team_id=deployment.team_id,
        name=deployment.name,
        version=deployment.version,
        packages=json.dumps(deployment.packages)
    )
    db.add(db_deployment)
    db.commit()
    db.refresh(db_deployment)
    
    return Deployment(
        id=db_deployment.id,
        team_id=db_deployment.team_id,
        name=db_deployment.name,
        version=db_deployment.version,
        packages=json.loads(db_deployment.packages),
        created_at=db_deployment.created_at,
        updated_at=db_deployment.updated_at
    )


@router.put("/deployments/{deployment_id}/scan", response_model=List[Exposure])
async def scan_deployment(
    deployment_id: int,
    scan_request: ScanRequest,
    idempotency_key: str = Header(None),
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["scanner", "ops"])
    
    deployment = db.query(DeploymentDB).filter(DeploymentDB.id == deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    if idempotency_key:
        hashed_key = hash_idempotency_key(idempotency_key)
        existing_exposures = db.query(ExposureDB).filter(
            ExposureDB.deployment_id == deployment_id
        ).all()
        if existing_exposures:
            return [Exposure(
                id=exp.id,
                deployment_id=exp.deployment_id,
                advisory_id=exp.advisory_id,
                package_name=exp.package_name,
                package_version=exp.package_version,
                advisory_severity=exp.advisory_severity,
                exploited_status=exp.exploited_status,
                risk_score=exp.risk_score,
                created_at=exp.created_at
            ) for exp in existing_exposures]
    
    exposure_service = ExposureService(db)
    exposures = exposure_service.calculate_exposures(deployment_id, scan_request.packages)
    
    for exposure in exposures:
        db.add(exposure)
    db.commit()
    
    return [Exposure(
        id=exp.id,
        deployment_id=exp.deployment_id,
        advisory_id=exp.advisory_id,
        package_name=exp.package_name,
        package_version=exp.package_version,
        advisory_severity=exp.advisory_severity,
        exploited_status=exp.exploited_status,
        risk_score=exp.risk_score,
        created_at=exp.created_at
    ) for exp in exposures]


@router.get("/releases", response_model=List[Release])
async def get_releases(
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    releases = db.query(ReleaseDB).offset(skip).limit(limit).all()
    return [Release(
        id=release.id,
        team_id=release.team_id,
        name=release.name,
        version=release.version,
        description=release.description,
        created_at=release.created_at,
        updated_at=release.updated_at
    ) for release in releases]


@router.post("/releases", response_model=Release)
async def create_release(
    release: Release,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["team", "ops"])
    
    db_release = ReleaseDB(
        team_id=release.team_id,
        name=release.name,
        version=release.version,
        description=release.description
    )
    db.add(db_release)
    db.commit()
    db.refresh(db_release)
    
    return Release(
        id=db_release.id,
        team_id=db_release.team_id,
        name=db_release.name,
        version=db_release.version,
        description=db_release.description,
        created_at=db_release.created_at,
        updated_at=db_release.updated_at
    )


@router.get("/advisories", response_model=List[Advisory])
async def get_advisories(
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    advisories = db.query(AdvisoryDB).offset(skip).limit(limit).all()
    return [Advisory(
        id=advisory.id,
        cve_id=advisory.cve_id,
        title=advisory.title,
        severity=advisory.severity,
        description=advisory.description,
        affected_packages=json.loads(advisory.affected_packages),
        published_at=advisory.published_at,
        exploited_status=advisory.exploited_status,
        created_at=advisory.created_at,
        updated_at=advisory.updated_at
    ) for advisory in advisories]


@router.post("/advisories", response_model=Advisory)
async def create_advisory(
    advisory: Advisory,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "ops"])
    
    db_advisory = AdvisoryDB(
        cve_id=advisory.cve_id,
        title=advisory.title,
        severity=advisory.severity,
        description=advisory.description,
        affected_packages=json.dumps(advisory.affected_packages),
        published_at=advisory.published_at,
        exploited_status=advisory.exploited_status
    )
    db.add(db_advisory)
    db.commit()
    db.refresh(db_advisory)
    
    return Advisory(
        id=db_advisory.id,
        cve_id=db_advisory.cve_id,
        title=db_advisory.title,
        severity=db_advisory.severity,
        description=db_advisory.description,
        affected_packages=json.loads(db_advisory.affected_packages),
        published_at=db_advisory.published_at,
        exploited_status=db_advisory.exploited_status,
        created_at=db_advisory.created_at,
        updated_at=db_advisory.updated_at
    )


@router.get("/plans", response_model=List[Plan])
async def get_plans(
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    plans = db.query(PlanDB).offset(skip).limit(limit).all()
    return [Plan(
        id=plan.id,
        team_id=plan.team_id,
        day=plan.day,
        total_exposures=plan.total_exposures,
        open_exposures=plan.open_exposures,
        overdue_exposures=plan.overdue_exposures,
        exploited_open_exposures=plan.exploited_open_exposures,
        risk_score=plan.risk_score,
        created_at=plan.created_at
    ) for plan in plans]


@router.get("/summary", response_model=Summary)
async def get_summary(
    day: datetime,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    
    plans = db.query(PlanDB).filter(PlanDB.day == day).all()
    
    if not plans:
        return Summary(
            day=day,
            open_exposures=0,
            overdue_exposures=0,
            exploited_open_exposures=0,
            risk_score=0.0
        )
    
    total_open = sum(plan.open_exposures for plan in plans)
    total_overdue = sum(plan.overdue_exposures for plan in plans)
    total_exploited = sum(plan.exploited_open_exposures for plan in plans)
    avg_risk = sum(plan.risk_score for plan in plans) / len(plans)
    
    return Summary(
        day=day,
        open_exposures=total_open,
        overdue_exposures=total_overdue,
        exploited_open_exposures=total_exploited,
        risk_score=avg_risk
    )


# Yanks endpoint
@router.post("/yanks", response_model=Dict[str, Any])
async def create_yank(
    yank_data: Dict[str, Any],
    idempotency_key: str = Header(None),
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed"])
    
    # Validate idempotency key
    if idempotency_key is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required"
        )
    
    # Check if request already processed
    hashed_key = hash_idempotency_key(idempotency_key)
    existing = db.query(YankDB).filter(YankDB.idempotency_key == hashed_key).first()
    if existing:
        return {"yank": {
            "ecosystem": existing.ecosystem,
            "package": existing.package,
            "version": existing.version,
            "day": existing.day
        }}
    
    # Validate required fields
    required_fields = ["ecosystem", "package", "version", "day"]
    for field in required_fields:
        if field not in yank_data:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Missing required field: {field}"
            )
    
    # Create yank
    yank_service = YankService(db)
    yank = yank_service.create_yank(
        ecosystem=Ecosystem(yank_data["ecosystem"]),
        package=yank_data["package"],
        version=yank_data["version"],
        day=yank_data["day"]
    )
    
    # Store idempotency key
    yank.idempotency_key = hashed_key
    db.commit()
    
    return {"yank": {
        "ecosystem": yank.ecosystem,
        "package": yank.package,
        "version": yank.version,
        "day": yank.day
    }}


# Freezes endpoint
@router.post("/freezes", response_model=Dict[str, Any])
async def create_freeze(
    freeze_data: Dict[str, Any],
    idempotency_key: str = Header(None),
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    
    # Check permissions - team can only freeze their own deployments, ops can freeze all
    if user["role"] == "team":
        # Verify deployment belongs to user's team (simplified - in real app would get team_id from user)
        deployment_id = freeze_data.get("deployment_id")
        if not deployment_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Missing deployment_id"
            )
        # Additional team ownership check would go here
    
    check_role(user, ["team", "ops"])
    
    # Validate idempotency key
    if idempotency_key is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header is required"
        )
    
    # Check if request already processed
    hashed_key = hash_idempotency_key(idempotency_key)
    existing = db.query(FreezeDB).filter(FreezeDB.idempotency_key == hashed_key).first()
    if existing:
        return {"freeze": {
            "deployment_id": existing.deployment_id,
            "from": existing.from_day,
            "until": existing.until_day,
            "day": existing.day
        }}
    
    # Validate required fields
    required_fields = ["deployment_id", "from", "until", "day"]
    for field in required_fields:
        if field not in freeze_data:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Missing required field: {field}"
            )
    
    # Create freeze
    freeze_service = FreezeService(db)
    freeze = freeze_service.create_freeze(
        deployment_id=freeze_data["deployment_id"],
        from_day=freeze_data["from"],
        until_day=freeze_data["until"],
        day=freeze_data["day"]
    )
    
    # Store idempotency key
    freeze.idempotency_key = hashed_key
    db.commit()
    
    return {"freeze": {
        "deployment_id": freeze.deployment_id,
        "from": freeze.from_day,
        "until": freeze.until_day,
        "day": freeze.day
    }}


# Exposures endpoint with ecosystem filter
@router.get("/exposures", response_model=List[Exposure])
async def get_exposures(
    deployment_id: Optional[int] = None,
    ecosystem: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    
    query = db.query(ExposureDB)
    
    if deployment_id:
        query = query.filter(ExposureDB.deployment_id == deployment_id)
    
    if ecosystem:
        query = query.filter(ExposureDB.ecosystem == ecosystem)
    
    exposures = query.offset(skip).limit(limit).all()
    
    return [Exposure(
        id=exposure.id,
        deployment_id=exposure.deployment_id,
        advisory_id=exposure.advisory_id,
        package_name=exposure.package_name,
        package_version=exposure.package_version,
        ecosystem=Ecosystem(exposure.ecosystem),
        advisory_severity=exposure.advisory_severity,
        exploited_status=exposure.exploited_status,
        risk_score=exposure.risk_score,
        created_at=exposure.created_at
    ) for exposure in exposures]


# Dashboard endpoint
@router.get("/dashboard")
async def get_dashboard():
    # Serve dashboard HTML
    from fastapi.responses import HTMLResponse
    import os
    
    dashboard_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    if os.path.exists(dashboard_path):
        with open(dashboard_path, 'r') as f:
            html_content = f.read()
        return HTMLResponse(content=html_content)
    else:
        return HTMLResponse(content="<h1>Dashboard not found</h1>", status_code=404)


# New releases endpoint with requirements support
@router.post("/releases", response_model=Release)
async def create_release_with_requirements(
    release_data: Dict[str, Any],
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["team", "ops"])
    
    # Validate required fields
    required_fields = ["team_id", "name", "version"]
    for field in required_fields:
        if field not in release_data:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Missing required field: {field}"
            )
    
    # Validate requirements
    if "requires" in release_data:
        requirements = release_data["requires"]
        if len(requirements) > 10:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Maximum 10 requirements per release"
            )
        
        for req in requirements:
            if "package" not in req or "range" not in req:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Requirement must contain 'package' and 'range'"
                )
            
            # Validate range format
            version_range = req["range"]
            if "introduced" not in version_range and "fixed" not in version_range:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Range must contain either 'introduced' or 'fixed' or both"
                )
    
    release_service = ReleaseService(db)
    release = release_service.create_release(release_data)
    
    return Release(
        id=release.id,
        team_id=release.team_id,
        name=release.name,
        version=release.version,
        description=release.description,
        requires=json.loads(release.requires) if release.requires else [],
        created_at=release.created_at,
        updated_at=release.updated_at
    )


# Updated exposures endpoint with as_of parameter
@router.get("/exposures", response_model=List[Exposure])
async def get_exposures(
    deployment_id: Optional[int] = None,
    ecosystem: Optional[str] = None,
    as_of: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    
    # Validate as_of parameter
    if as_of is not None:
        if not isinstance(as_of, int) or as_of < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="as_of must be a positive integer"
            )
        
        # Get exposures as of specific day
        history_service = HistoryService(db)
        exposures = history_service.get_exposures_as_of(as_of, limit, skip)
    else:
        # Get current exposures
        query = db.query(ExposureDB)
        
        if deployment_id:
            query = query.filter(ExposureDB.deployment_id == deployment_id)
        
        if ecosystem:
            query = query.filter(ExposureDB.ecosystem == ecosystem)
        
        exposures = query.offset(skip).limit(limit).all()
    
    # Convert to response model
    result = []
    for exposure in exposures:
        via = json.loads(exposure.via) if exposure.via else []
        result.append(Exposure(
            id=exposure.id,
            deployment_id=exposure.deployment_id,
            advisory_id=exposure.advisory_id,
            package_name=exposure.package_name,
            package_version=exposure.package_version,
            ecosystem=Ecosystem(exposure.ecosystem),
            advisory_severity=exposure.advisory_severity,
            exploited_status=exposure.exploited_status,
            risk_score=exposure.risk_score,
            via=via,
            created_at=exposure.created_at
        ))
    
    return result


# Updated summary endpoint with as_of parameter
@router.get("/summary", response_model=Summary)
async def get_summary(
    day: Optional[int] = None,
    as_of: Optional[int] = None,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    
    # Use as_of if provided, otherwise use day
    target_day = as_of if as_of is not None else day
    
    if target_day is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either 'day' or 'as_of' parameter is required"
        )
    
    history_service = HistoryService(db)
    summary = history_service.get_summary_as_of(target_day)
    
    return summary


# Updated deployments endpoint with as_of parameter
@router.get("/deployments/{deployment_id}")
async def get_deployment(
    deployment_id: int,
    as_of: Optional[int] = None,
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["feed", "scanner", "team", "ops"])
    
    if as_of is not None:
        if not isinstance(as_of, int) or as_of < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="as_of must be a positive integer"
            )
        
        # Get deployment as of specific day
        history_service = HistoryService(db)
        deployment = history_service.get_deployment_as_of(deployment_id, as_of)
    else:
        # Get current deployment
        deployment = db.query(DeploymentDB).filter(DeploymentDB.id == deployment_id).first()
    
    if not deployment:
        raise HTTPException(status_code=404, detail="Deployment not found")
    
    return Deployment(
        id=deployment.id,
        team_id=deployment.team_id,
        name=deployment.name,
        version=deployment.version,
        packages=json.loads(deployment.packages),
        created_at=deployment.created_at,
        updated_at=deployment.updated_at
    )


# Test import endpoint supporting stage-2 exports
@router.post("/_test/import")
async def test_import(
    import_data: Dict[str, Any],
    authorization: str = Header(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(authorization, db)
    check_role(user, ["ops"])
    
    # Validate import data structure
    if "releases" not in import_data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Import data must contain 'releases' field"
        )
    
    releases_data = import_data["releases"]
    
    # Process each release
    release_service = ReleaseService(db)
    imported_releases = []
    
    for release_data in releases_data:
        # Validate release data
        required_fields = ["team_id", "name", "version"]
        for field in required_fields:
            if field not in release_data:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Release missing required field: {field}"
                )
        
        # Create release (releases with no requirements are handled by default_factory=list)
        release = release_service.create_release(release_data)
        imported_releases.append({
            "id": release.id,
            "name": release.name,
            "version": release.version
        })
    
    return {"imported": imported_releases}