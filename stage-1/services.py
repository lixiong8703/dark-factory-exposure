from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import json
from models import AdvisorySeverity, ExploitedStatus
from database import AdvisoryDB, ExposureDB, PlanDB
from sqlalchemy.orm import Session


class AdvisoryService:
    def __init__(self, db: Session):
        self.db = db
    
    def get_all_advisories(self) -> List[AdvisoryDB]:
        return self.db.query(AdvisoryDB).all()
    
    def get_advisory_by_id(self, advisory_id: int) -> Optional[AdvisoryDB]:
        return self.db.query(AdvisoryDB).filter(AdvisoryDB.id == advisory_id).first()
    
    def create_advisory(self, advisory_data: Dict[str, Any]) -> AdvisoryDB:
        advisory = AdvisoryDB(
            cve_id=advisory_data["cve_id"],
            title=advisory_data["title"],
            severity=advisory_data["severity"],
            description=advisory_data["description"],
            affected_packages=json.dumps(advisory_data["affected_packages"]),
            published_at=datetime.fromisoformat(advisory_data["published_at"]),
            exploited_status=advisory_data.get("exploited_status", "not_exploited")
        )
        self.db.add(advisory)
        self.db.commit()
        self.db.refresh(advisory)
        return advisory
    
    def update_advisory(self, advisory_id: int, advisory_data: Dict[str, Any]) -> Optional[AdvisoryDB]:
        advisory = self.get_advisory_by_id(advisory_id)
        if not advisory:
            return None
        
        for key, value in advisory_data.items():
            if key == "affected_packages":
                value = json.dumps(value)
            elif key == "published_at":
                value = datetime.fromisoformat(value)
            setattr(advisory, key, value)
        
        advisory.updated_at = datetime.utcnow()
        self.db.commit()
        self.db.refresh(advisory)
        return advisory
    
    def delete_advisory(self, advisory_id: int) -> bool:
        advisory = self.get_advisory_by_id(advisory_id)
        if not advisory:
            return False
        
        self.db.delete(advisory)
        self.db.commit()
        return True


class ExposureService:
    def __init__(self, db: Session):
        self.db = db
    
    def calculate_exposures(self, deployment_id: int, packages: List[Dict[str, Any]]) -> List[ExposureDB]:
        exposures = []
        advisories = self.db.query(AdvisoryDB).all()
        
        for package in packages:
            package_name = package.get("name")
            package_version = package.get("version")
            
            for advisory in advisories:
                affected_packages = json.loads(advisory.affected_packages)
                
                for affected_pkg in affected_packages:
                    if (affected_pkg.get("name") == package_name and 
                        self._is_version_vulnerable(package_version, affected_pkg.get("version_range"))):
                        
                        risk_score = self._calculate_risk_score(
                            advisory.severity,
                            advisory.exploited_status
                        )
                        
                        exposure = ExposureDB(
                            deployment_id=deployment_id,
                            advisory_id=advisory.id,
                            package_name=package_name,
                            package_version=package_version,
                            advisory_severity=advisory.severity,
                            exploited_status=advisory.exploited_status,
                            risk_score=risk_score
                        )
                        exposures.append(exposure)
        
        return exposures
    
    def _is_version_vulnerable(self, package_version: str, version_range: str) -> bool:
        if not version_range:
            return False
        
        version_range = version_range.strip()
        if version_range.startswith(">=") and version_range[2:].strip() <= package_version:
            return True
        elif version_range.startswith("<=") and version_range[2:].strip() >= package_version:
            return True
        elif version_range.startswith("==") and version_range[2:].strip() == package_version:
            return True
        
        return False
    
    def _calculate_risk_score(self, severity: str, exploited_status: str) -> float:
        base_scores = {
            AdvisorySeverity.low: 20,
            AdvisorySeverity.medium: 40,
            AdvisorySeverity.high: 70,
            AdvisorySeverity.critical: 100
        }
        
        exploited_multiplier = {
            ExploitedStatus.not_exploited: 1.0,
            ExploitedStatus.exploited: 1.5,
            ExploitedStatus.in_wild: 2.0
        }
        
        base_score = base_scores.get(severity, 0)
        multiplier = exploited_multiplier.get(exploited_status, 1.0)
        
        return min(100, base_score * multiplier)
    
    def get_exposures_by_deployment(self, deployment_id: int) -> List[ExposureDB]:
        return self.db.query(ExposureDB).filter(ExposureDB.deployment_id == deployment_id).all()
    
    def delete_exposures_by_deployment(self, deployment_id: int) -> int:
        count = self.db.query(ExposureDB).filter(ExposureDB.deployment_id == deployment_id).count()
        self.db.query(ExposureDB).filter(ExposureDB.deployment_id == deployment_id).delete()
        self.db.commit()
        return count


class PlanService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_plan(self, team_id: int, day: datetime, exposures: List[ExposureDB]) -> PlanDB:
        total_exposures = len(exposures)
        open_exposures = total_exposures
        overdue_exposures = sum(1 for exp in exposures if exp.exploited_status == ExploitedStatus.exploited)
        exploited_open_exposures = overdue_exposures
        
        risk_score = sum(exp.risk_score for exp in exposures) / max(total_exposures, 1)
        
        plan = PlanDB(
            team_id=team_id,
            day=day,
            total_exposures=total_exposures,
            open_exposures=open_exposures,
            overdue_exposures=overdue_exposures,
            exploited_open_exposures=exploited_open_exposures,
            risk_score=risk_score
        )
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan
    
    def get_plan_by_team_and_day(self, team_id: int, day: datetime) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id,
            PlanDB.day == day
        ).first()
    
    def get_latest_plan(self, team_id: int) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id
        ).order_by(PlanDB.day.desc()).first()