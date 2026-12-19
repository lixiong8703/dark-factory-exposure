from fastapi import APIRouter, Depends, HTTPException, status, Header
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import json

from database import SessionLocal, TeamDB, DeploymentDB, ReleaseDB, AdvisoryDB, ExposureDB, PlanDB
from models import *
from auth import verify_token, generate_idempotency_key, hash_idempotency_key
from services import AdvisoryService, ExposureService, PlanService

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