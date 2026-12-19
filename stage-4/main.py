from fastapi import FastAPI, Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
import json

from database import SessionLocal, create_tables
from models import *
from auth import verify_token, create_access_token, get_password_hash
from services import AdvisoryService, ExposureService, PlanService, YankService, FreezeService, HistoryService, ReleaseService, AdvisoryAmendmentService, ExploitedService, AcceptanceService
from database import TeamDB, DeploymentDB, ReleaseDB, AdvisoryDB, ExposureDB, PlanDB, YankDB, FreezeDB
from api import router
from version_system import VersionParser, Ecosystem

app = FastAPI(title="Exposure Service", version="1.0.0")

security = HTTPBearer()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()





@app.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="healthy",
        timestamp=datetime.now(timezone.utc),
        version="1.0.0"
    )


@app.post("/auth/login", response_model=Token)
async def login(username: str, password: str, db: Session = Depends(get_db)):
    user = {
        "username": username,
        "role": "feed"
    }
    
    access_token = create_access_token(data=user)
    return {"access_token": access_token, "token_type": "bearer"}


def create_test_user(db: Session):
    existing_user = db.query(TeamDB).filter(TeamDB.name == "test_team").first()
    if not existing_user:
        test_team = TeamDB(
            name="test_team",
            description="Test team for validation"
        )
        db.add(test_team)
        db.commit()
        db.refresh(test_team)
        
        test_deployment = DeploymentDB(
            team_id=test_team.id,
            name="test_deployment",
            version="1.0.0",
            packages=json.dumps([{"name": "test_package", "version": "1.0.0"}])
        )
        db.add(test_deployment)
        db.commit()
        
        test_advisory = AdvisoryDB(
            cve_id="CVE-2023-1234",
            title="Test Advisory",
            severity="high",
            description="Test advisory description",
            affected_packages=json.dumps([{"name": "test_package", "version_range": ">=1.0.0"}]),
            published_at=datetime.now(timezone.utc),
            exploited_status="not_exploited"
        )
        db.add(test_advisory)
        db.commit()


@app.post("/_test/reset")
async def reset_database(db: Session = Depends(get_db)):
    db.query(ExposureDB).delete()
    db.query(PlanDB).delete()
    db.query(ReleaseDB).delete()
    db.query(DeploymentDB).delete()
    db.query(AdvisoryDB).delete()
    db.query(TeamDB).delete()
    db.commit()
    
    create_test_user(db)
    return {"message": "Database reset successfully"}


@app.get("/_test/export")
async def export_database(db: Session = Depends(get_db)):
    data = {
        "teams": [],
        "deployments": [],
        "releases": [],
        "advisories": [],
        "exposures": [],
        "plans": []
    }
    
    for team in db.query(TeamDB).all():
        data["teams"].append({
            "id": team.id,
            "name": team.name,
            "description": team.description,
            "created_at": team.created_at.isoformat() if team.created_at else None,
            "updated_at": team.updated_at.isoformat() if team.updated_at else None
        })
    
    for deployment in db.query(DeploymentDB).all():
        data["deployments"].append({
            "id": deployment.id,
            "team_id": deployment.team_id,
            "name": deployment.name,
            "version": deployment.version,
            "packages": json.loads(deployment.packages),
            "created_at": deployment.created_at.isoformat() if deployment.created_at else None,
            "updated_at": deployment.updated_at.isoformat() if deployment.updated_at else None
        })
    
    for advisory in db.query(AdvisoryDB).all():
        data["advisories"].append({
            "id": advisory.id,
            "cve_id": advisory.cve_id,
            "title": advisory.title,
            "severity": advisory.severity,
            "description": advisory.description,
            "affected_packages": json.loads(advisory.affected_packages),
            "published_at": advisory.published_at.isoformat(),
            "exploited_status": advisory.exploited_status,
            "created_at": advisory.created_at.isoformat() if advisory.created_at else None,
            "updated_at": advisory.updated_at.isoformat() if advisory.updated_at else None
        })
    
    return data


@app.post("/_test/import")
async def import_database(data: dict, db: Session = Depends(get_db)):
    # Handle both stage-1 and stage-2 import formats
    if "releases" in data:
        # Stage-2 format - process releases
        release_service = ReleaseService(db)
        
        for release_data in data.get("releases", []):
            # Validate release data
            required_fields = ["team_id", "name", "version"]
            for field in required_fields:
                if field not in release_data:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Release missing required field: {field}"
                    )
            
            # Create release with optional requirements
            release = release_service.create_release(release_data)
    
    else:
        # Stage-1 format - process teams, deployments, advisories
        for team_data in data.get("teams", []):
            team = TeamDB(**team_data)
            db.add(team)
        
        for deployment_data in data.get("deployments", []):
            deployment = DeploymentDB(
                team_id=deployment_data["team_id"],
                name=deployment_data["name"],
                version=deployment_data["version"],
                packages=deployment_data["packages"],
                created_at=datetime.fromisoformat(deployment_data["created_at"]) if deployment_data.get("created_at") else datetime.utcnow(),
                updated_at=datetime.fromisoformat(deployment_data["updated_at"]) if deployment_data.get("updated_at") else datetime.utcnow()
            )
            db.add(deployment)
        
        for advisory_data in data.get("advisories", []):
            advisory = AdvisoryDB(
                cve_id=advisory_data["cve_id"],
                title=advisory_data["title"],
                severity=advisory_data["severity"],
                description=advisory_data["description"],
                affected_packages=json.dumps(advisory_data["affected_packages"]),
                published_at=datetime.fromisoformat(advisory_data["published_at"]),
                exploited_status=advisory_data.get("exploited_status", "not_exploited"),
                created_at=datetime.fromisoformat(advisory_data["created_at"]) if advisory_data.get("created_at") else datetime.utcnow(),
                updated_at=datetime.fromisoformat(advisory_data["updated_at"]) if advisory_data.get("updated_at") else datetime.utcnow()
            )
            db.add(advisory)
    
    db.commit()
    return {"message": "Database imported successfully"}


@app.get("/dashboard")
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


if __name__ == "__main__":
    create_tables()
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)