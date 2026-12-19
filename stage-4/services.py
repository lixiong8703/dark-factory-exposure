from typing import List, Dict, Any, Optional, Set
from datetime import datetime, timedelta
import json
from models import AdvisorySeverity, ExploitedStatus, Ecosystem, Summary
from database import AdvisoryDB, ExposureDB, PlanDB, YankDB, FreezeDB, TeamDB, DeploymentDB, ReleaseDB, AcceptanceDB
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
        
        # Get all releases to check requirements
        releases = self.db.query(ReleaseDB).all()
        release_map = {r.name: r for r in releases}
        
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
                        
                        # Calculate via field
                        via_packages = self._calculate_via_packages(packages, package_name, ecosystem, release_map, day)
                        
                        exposure = ExposureDB(
                            deployment_id=deployment_id,
                            advisory_id=advisory.id,
                            package_name=package_name,
                            package_version=package_version,
                            ecosystem=ecosystem,
                            advisory_severity=advisory.severity,
                            exploited_status=advisory.exploited_status,
                            risk_score=risk_score,
                            via=json.dumps(via_packages)
                        )
                        exposures.append(exposure)
        
        return exposures
    
    def _calculate_via_packages(self, packages: List[Dict[str, Any]], target_package: str, 
                               target_ecosystem: Ecosystem, release_map: Dict[str, ReleaseDB], day: int) -> List[str]:
        """Calculate top-level packages that can reach the target package via requirements"""
        visited = set()
        result = []
        
        # Build dependency graph
        graph = {}
        for pkg in packages:
            pkg_name = pkg.get("name")
            pkg_version = pkg.get("version")
            pkg_ecosystem = Ecosystem(pkg.get("ecosystem", "plain"))
            
            graph[pkg_name] = set()
            
            # Check if this package has requirements that point to other packages
            if pkg_name in release_map:
                release = release_map[pkg_name]
                if release.requires:
                    requirements = json.loads(release.requires)
                    for req in requirements:
                        req_package = req.get("package")
                        if req_package in graph:
                            graph[pkg_name].add(req_package)
        
        # Find all packages that can reach the target package
        def find_reaching_packages(current_package, path):
            if current_package == target_package:
                # Add all packages in the path that are top-level
                for pkg in path:
                    if self._is_top_level(pkg, graph, path) and pkg not in result:
                        result.append(pkg)
                return
            
            if current_package in visited:
                return
            
            visited.add(current_package)
            
            for neighbor in graph.get(current_package, []):
                if neighbor not in path:
                    find_reaching_packages(neighbor, path + [current_package])
        
        # Start from each package
        for pkg in packages:
            pkg_name = pkg.get("name")
            if pkg_name not in visited:
                find_reaching_packages(pkg_name, [])
        
        return sorted(result)
    
    def _is_top_level(self, package_name: str, graph: Dict[str, Set[str]], path: List[str]) -> bool:
        """Check if a package is top-level (no other package in the path requires it)"""
        for pkg in path:
            if pkg in graph and package_name in graph[pkg]:
                return False
        return True


class AdvisoryAmendmentService:
    """Service for handling advisory amendments and withdrawals"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_amendment(self, advisory_id: int, amendment_type: str, old_value: Dict[str, Any], 
                        new_value: Dict[str, Any]) -> AdvisoryDB:
        """Create an amendment for an advisory"""
        advisory = self.db.query(AdvisoryDB).filter(AdvisoryDB.id == advisory_id).first()
        if not advisory:
            raise ValueError(f"Advisory {advisory_id} not found")
        
        # Update the advisory based on amendment type
        if amendment_type == "ranges":
            # Update affected packages with new ranges
            affected_packages = json.loads(advisory.affected_packages)
            for pkg in affected_packages:
                if pkg.get("name") in old_value.get("packages", []):
                    pkg.update(new_value)
            advisory.affected_packages = json.dumps(affected_packages)
        elif amendment_type == "severity":
            advisory.severity = new_value.get("severity")
        
        advisory.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(advisory)
        return advisory
    
    def withdraw_advisory(self, advisory_id: int, day: int) -> AdvisoryDB:
        """Withdraw an advisory"""
        advisory = self.db.query(AdvisoryDB).filter(AdvisoryDB.id == advisory_id).first()
        if not advisory:
            raise ValueError(f"Advisory {advisory_id} not found")
        
        advisory.withdrawn_day = day
        advisory.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(advisory)
        return advisory
    
    def get_amended_advisories(self, day: Optional[int] = None) -> List[AdvisoryDB]:
        """Get all advisories that have been amended"""
        query = self.db.query(AdvisoryDB).filter(AdvisoryDB.amended_day.isnot(None))
        if day:
            query = query.filter(AdvisoryDB.amended_day <= day)
        return query.all()


class ExploitedService:
    """Service for handling exploited status updates"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def mark_as_exploited(self, advisory_id: int, since: Optional[int] = None) -> AdvisoryDB:
        """Mark an advisory as exploited"""
        advisory = self.db.query(AdvisoryDB).filter(AdvisoryDB.id == advisory_id).first()
        if not advisory:
            raise ValueError(f"Advisory {advisory_id} not found")
        
        advisory.exploited_status = "exploited"
        advisory.updated_at = datetime.now()
        self.db.commit()
        self.db.refresh(advisory)
        return advisory
    
    def get_exploited_advisories(self, since: Optional[int] = None) -> List[AdvisoryDB]:
        """Get all advisories marked as exploited"""
        query = self.db.query(AdvisoryDB).filter(AdvisoryDB.exploited_status == "exploited")
        if since:
            query = query.filter(AdvisoryDB.updated_at >= datetime.fromordinal(since + 1))
        return query.all()


class AcceptanceService:
    """Service for handling risk acceptances"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_acceptance(self, deployment_id: str, advisory_id: int, day: int, until: int) -> AcceptanceDB:
        """Create a risk acceptance"""
        acceptance = AcceptanceDB(
            deployment_id=deployment_id,
            advisory_id=advisory_id,
            day=day,
            until=until
        )
        self.db.add(acceptance)
        self.db.commit()
        self.db.refresh(acceptance)
        return acceptance
    
    def get_acceptances_by_deployment(self, deployment_id: str, day: Optional[int] = None) -> List[AcceptanceDB]:
        """Get all acceptances for a deployment"""
        query = self.db.query(AcceptanceDB).filter(AcceptanceDB.deployment_id == deployment_id)
        if day:
            query = query.filter(AcceptanceDB.day <= day)
        return query.all()
    
    def get_active_acceptances(self, day: int) -> List[AcceptanceDB]:
        """Get all active acceptances for a given day"""
        return self.db.query(AcceptanceDB).filter(
            AcceptanceDB.day <= day,
            AcceptanceDB.until >= day
        ).all()


class HistoryService:
    """Service for handling historical data queries"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_exposures_at_day(self, day: int, ecosystem: Optional[Ecosystem] = None, 
                           known: Optional[bool] = None) -> List[ExposureDB]:
        """Get exposures at a specific day"""
        query = self.db.query(ExposureDB).join(AdvisoryDB).join(DeploymentDB).join(TeamDB)
        
        # Filter by day (exposures created on or before this day)
        query = query.filter(ExposureDB.created_at <= datetime.fromordinal(day + 1))
        
        # Filter by ecosystem if specified
        if ecosystem:
            query = query.filter(ExposureDB.ecosystem == ecosystem)
        
        # Filter by known status if specified
        if known is not None:
            if known:
                # Only show exposures for advisories published on or before this day
                query = query.filter(AdvisoryDB.published_at <= datetime.fromordinal(day + 1))
            else:
                # Only show exposures for advisories published after this day
                query = query.filter(AdvisoryDB.published_at > datetime.fromordinal(day + 1))
        
        return query.all()
    
    def get_summary_at_day(self, day: int, ecosystem: Optional[Ecosystem] = None, 
                          known: Optional[bool] = None) -> Summary:
        """Get summary at a specific day"""
        exposures = self.get_exposures_at_day(day, ecosystem, known)
        
        open_exposures = len([e for e in exposures if e.accepted_until is None or e.accepted_until < day])
        overdue_exposures = len([e for e in exposures if e.accepted_until is None and e.fix_by and e.fix_by < day])
        exploited_open_exposures = len([e for e in exposures if e.accepted_until is None and 
                                      e.exploited_status == "exploited"])
        
        risk_score = sum(e.risk_score for e in exposures if e.accepted_until is None or e.accepted_until < day)
        risk_score = risk_score / max(len(exposures), 1)  # Average risk score
        
        return Summary(
            day=day,
            open_exposures=open_exposures,
            overdue_exposures=overdue_exposures,
            exploited_open_exposures=exploited_open_exposures,
            risk_score=risk_score
        )
        return True
    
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
        
        # Calculate slots based on new rules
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
        """Calculate slots based on new rules:
        Rule 3: After upgrades, every requirement of upgraded packages holds, and every requirement on upgraded packages holds
        Rule 4: A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one deployment, 
                which rule 3 allows to be added to the plan together, would close an open exposure.
        """
        # For now, implement the basic slot calculation based on ecosystem rules
        # The full Rule 3 and Rule 4 logic would be more complex and require additional analysis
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
    
    def can_add_upgrades_together(self, deployment_id: int, upgrades: List[Dict[str, Any]]) -> bool:
        """Check if upgrades can be added together according to Rule 3"""
        # This is a simplified implementation - full Rule 3 logic would require
        # checking that all requirements of upgraded packages hold and all requirements on upgraded packages hold
        return True
    
    def find_minimal_upgrade_set(self, deployment_id: int, exposures: List[ExposureDB], max_slots: int) -> List[Dict[str, Any]]:
        """Find minimal set of upgrades that can close exposures according to Rule 4"""
        # This is a simplified implementation - full Rule 4 logic would be complex
        # and require finding the minimal set of upgrades that can close exposures
        # while respecting the slot constraint
        return []
    
    def get_plan_by_team_and_day(self, team_id: int, day: datetime) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id,
            PlanDB.day == day
        ).first()
    
    def get_latest_plan(self, team_id: int) -> Optional[PlanDB]:
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id
        ).order_by(PlanDB.day.desc()).first()


class HistoryService:
    """Service for handling historical data queries with as_of parameter"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_exposures_as_of(self, as_of_day: int, limit: int = 100, after: int = 0) -> List[ExposureDB]:
        """Get exposures as they stood at the end of as_of_day"""
        exposures = self.db.query(ExposureDB).filter(
            ExposureDB.created_at <= datetime.fromordinal(as_of_day + 1)  # end of day
        ).offset(after).limit(limit).all()
        
        # Update exploited_status and overdue based on as_of_day
        for exposure in exposures:
            if exposure.advisory:
                advisory = exposure.advisory
                if hasattr(advisory, 'exploited_day'):
                    exposure.exploited_status = "exploited" if advisory.exploited_day <= as_of_day else "not_exploited"
                
                if exposure.fix_by and exposure.fix_by < as_of_day:
                    exposure.overdue = True
        
        return exposures
    
    def get_summary_as_of(self, as_of_day: int) -> Summary:
        """Get summary as it stood at the end of as_of_day"""
        exposures = self.get_exposures_as_of(as_of_day)
        
        open_exposures = len(exposures)
        overdue_exposures = sum(1 for exp in exposures if exp.fix_by and exp.fix_by < as_of_day)
        exploited_open_exposures = sum(1 for exp in exposures if exp.exploited_status == "exploited")
        
        risk_score = sum(exp.risk_score for exp in exposures) / max(open_exposures, 1)
        
        return Summary(
            day=as_of_day,
            open_exposures=open_exposures,
            overdue_exposures=overdue_exposures,
            exploited_open_exposures=exploited_open_exposures,
            risk_score=risk_score
        )
    
    def get_deployment_as_of(self, deployment_id: int, as_of_day: int) -> Optional[DeploymentDB]:
        """Get deployment as it stood at the end of as_of_day"""
        return self.db.query(DeploymentDB).filter(
            DeploymentDB.id == deployment_id,
            DeploymentDB.created_at <= datetime.fromordinal(as_of_day + 1)
        ).first()
    
    def get_plan_as_of(self, team_id: int, as_of_day: int) -> Optional[PlanDB]:
        """Get plan as it stood at the end of as_of_day"""
        return self.db.query(PlanDB).filter(
            PlanDB.team_id == team_id,
            PlanDB.day <= datetime.fromordinal(as_of_day + 1)
        ).order_by(PlanDB.day.desc()).first()


class ReleaseService:
    """Service for handling releases with requirements"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def create_release(self, release_data: Dict[str, Any]) -> ReleaseDB:
        """Create a release with optional requirements"""
        requirements = release_data.get("requires", [])
        requirements_json = json.dumps(requirements) if requirements else None
        
        release = ReleaseDB(
            team_id=release_data["team_id"],
            name=release_data["name"],
            version=release_data["version"],
            description=release_data.get("description"),
            requires=requirements_json
        )
        self.db.add(release)
        self.db.commit()
        self.db.refresh(release)
        return release
    
    def get_release_by_id(self, release_id: int) -> Optional[ReleaseDB]:
        return self.db.query(ReleaseDB).filter(ReleaseDB.id == release_id).first()
    
    def get_releases_by_team(self, team_id: int) -> List[ReleaseDB]:
        return self.db.query(ReleaseDB).filter(ReleaseDB.team_id == team_id).all()
    
    def check_requirement_holds(self, release: ReleaseDB, required_package: str, 
                              required_version: str, ecosystem: Ecosystem, day: int) -> bool:
        """Check if a requirement holds for a given version"""
        if not release.requires:
            return False
        
        requirements = json.loads(release.requires)
        for req in requirements:
            if req.get("package") == required_package:
                version_range = req.get("range", {})
                introduced = version_range.get("introduced")
                fixed = version_range.get("fixed")
                
                # Check if version is in range
                if introduced and fixed:
                    return (VersionParser.compare(ecosystem, required_version, introduced) >= 0 and
                            VersionParser.compare(ecosystem, required_version, fixed) < 0)
                elif introduced:
                    return VersionParser.compare(ecosystem, required_version, introduced) >= 0
                elif fixed:
                    return VersionParser.compare(ecosystem, required_version, fixed) < 0
        
        return False