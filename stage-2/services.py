from typing import List, Dict, Any, Optional, Set
from datetime import datetime, timedelta
import json
from models import AdvisorySeverity, ExploitedStatus, Ecosystem
from database import AdvisoryDB, ExposureDB, PlanDB, YankDB, FreezeDB
from sqlalchemy.orm import Session
from version_system import VersionParser


class YankService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_yank(self, ecosystem: Ecosystem, package: str, version: str, day: int) -> YankDB:
        # Check if yank already exists
        existing = self.db.query(YankDB).filter(
            YankDB.ecosystem == ecosystem,
            YankDB.package == package,
            YankDB.version == version,
            YankDB.day == day
        ).first()
        
        if existing:
            return existing
        
        yank = YankDB(
            ecosystem=ecosystem,
            package=package,
            version=version,
            day=day
        )
        self.db.add(yank)
        self.db.commit()
        self.db.refresh(yank)
        return yank
    
    def get_yanks(self, ecosystem: Optional[Ecosystem] = None, package: Optional[str] = None) -> List[YankDB]:
        query = self.db.query(YankDB)
        if ecosystem:
            query = query.filter(YankDB.ecosystem == ecosystem)
        if package:
            query = query.filter(YankDB.package == package)
        return query.all()
    
    def is_version_yanked(self, ecosystem: Ecosystem, package: str, version: str, day: int) -> bool:
        return self.db.query(YankDB).filter(
            YankDB.ecosystem == ecosystem,
            YankDB.package == package,
            YankDB.version == version,
            YankDB.day <= day
        ).first() is not None


class FreezeService:
    def __init__(self, db: Session):
        self.db = db
    
    def create_freeze(self, deployment_id: str, from_day: int, until_day: int, day: int) -> FreezeDB:
        # Check if freeze already exists
        existing = self.db.query(FreezeDB).filter(
            FreezeDB.deployment_id == deployment_id,
            FreezeDB.from_day == from_day,
            FreezeDB.until_day == until_day,
            FreezeDB.day == day
        ).first()
        
        if existing:
            return existing
        
        freeze = FreezeDB(
            deployment_id=deployment_id,
            from_day=from_day,
            until_day=until_day,
            day=day
        )
        self.db.add(freeze)
        self.db.commit()
        self.db.refresh(freeze)
        return freeze
    
    def get_freezes(self, deployment_id: Optional[str] = None) -> List[FreezeDB]:
        query = self.db.query(FreezeDB)
        if deployment_id:
            query = query.filter(FreezeDB.deployment_id == deployment_id)
        return query.all()
    
    def is_deployment_frozen(self, deployment_id: str, day: int) -> bool:
        return self.db.query(FreezeDB).filter(
            FreezeDB.deployment_id == deployment_id,
            FreezeDB.from_day <= day,
            FreezeDB.until_day >= day
        ).first() is not None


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
    
    def calculate_exposures(self, deployment_id: int, packages: List[Dict[str, Any]], day: int) -> List[ExposureDB]:
        exposures = []
        advisories = self.db.query(AdvisoryDB).all()
        yank_service = YankService(self.db)
        
        for package in packages:
            package_name = package.get("name")
            package_version = package.get("version")
            ecosystem = Ecosystem(package.get("ecosystem", "plain"))
            
            # Skip if version is yanked
            if yank_service.is_version_yanked(ecosystem, package_name, package_version, day):
                continue
            
            for advisory in advisories:
                affected_packages = json.loads(advisory.affected_packages)
                
                for affected_pkg in affected_packages:
                    if (affected_pkg.get("name") == package_name and 
                        affected_pkg.get("ecosystem") == ecosystem and
                        self._is_version_vulnerable(package_version, affected_pkg.get("version_range"), ecosystem)):
                        
                        risk_score = self._calculate_risk_score(
                            advisory.severity,
                            advisory.exploited_status
                        )
                        
                        exposure = ExposureDB(
                            deployment_id=deployment_id,
                            advisory_id=advisory.id,
                            package_name=package_name,
                            package_version=package_version,
                            ecosystem=ecosystem,
                            advisory_severity=advisory.severity,
                            exploited_status=advisory.exploited_status,
                            risk_score=risk_score
                        )
                        exposures.append(exposure)
        
        return exposures
    
    def _is_version_vulnerable(self, package_version: str, version_range: str, ecosystem: Ecosystem) -> bool:
        if not version_range:
            return False
        
        version_range = version_range.strip()
        
        # Handle different version comparison patterns for different ecosystems
        if version_range.startswith(">="):
            threshold = version_range[2:].strip()
            return VersionParser.compare(ecosystem, package_version, threshold) >= 0
        elif version_range.startswith("<="):
            threshold = version_range[2:].strip()
            return VersionParser.compare(ecosystem, package_version, threshold) <= 0
        elif version_range.startswith("=="):
            threshold = version_range[2:].strip()
            return VersionParser.compare(ecosystem, package_version, threshold) == 0
        elif version_range.startswith(">"):
            threshold = version_range[1:].strip()
            return VersionParser.compare(ecosystem, package_version, threshold) > 0
        elif version_range.startswith("<"):
            threshold = version_range[1:].strip()
            return VersionParser.compare(ecosystem, package_version, threshold) < 0
        else:
            # Default to exact match if no operator specified
            return package_version == version_range
    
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
        
        # Calculate slots based on ecosystem rules
        slots = self._calculate_slots(exposures)
        
        plan = PlanDB(
            team_id=team_id,
            day=day,
            total_exposures=total_exposures,
            open_exposures=open_exposures,
            overdue_exposures=overdue_exposures,
            exploited_open_exposures=exploited_open_exposures,
            risk_score=risk_score,
            slots=slots
        )
        self.db.add(plan)
        self.db.commit()
        self.db.refresh(plan)
        return plan
    
    def _calculate_slots(self, exposures: List[ExposureDB]) -> int:
        """Calculate slots based on ecosystem rules:
        - plain packages: each upgrade takes one slot
        - wren/heron/crane packages: same package upgrade to same version shares one slot
        """
        slots = 0
        slot_groups = {}
        
        for exposure in exposures:
            key = (exposure.package_name, exposure.package_version, exposure.ecosystem)
            
            if exposure.ecosystem.value in ['wren', 'heron', 'crane']:
                # For wren/heron/crane, group by package and version
                package_key = (exposure.package_name, exposure.ecosystem)
                if package_key not in slot_groups:
                    slot_groups[package_key] = set()
                slot_groups[package_key].add(exposure.package_version)
            else:
                # For plain, each version gets its own slot
                slots += 1
        
        # Add slots for wren/heron/crane packages (one slot per unique version per package)
        for versions in slot_groups.values():
            slots += len(versions)
        
        return slots
    
    def get_plan_by_team_and_day(self, team_id: int, day: datetime) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id,
            PlanDB.day == day
        ).first()
    
    def get_latest_plan(self, team_id: int) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id
        ).order_by(PlanDB.day.desc()).first()