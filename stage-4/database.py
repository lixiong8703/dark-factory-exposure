from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Float, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.sql import func
from datetime import datetime
import os
from models import Ecosystem


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./exposure.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class TeamDB(Base):
    __tablename__ = "teams"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    deployments = relationship("DeploymentDB", back_populates="team")
    releases = relationship("ReleaseDB", back_populates="team")


class DeploymentDB(Base):
    __tablename__ = "deployments"
    
    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    name = Column(String(100), nullable=False)
    version = Column(String(50), nullable=False)
    packages = Column(Text, nullable=False)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    team = relationship("TeamDB", back_populates="deployments")
    exposures = relationship("ExposureDB", back_populates="deployment")


class AdvisoryDB(Base):
    __tablename__ = "advisories"
    
    id = Column(Integer, primary_key=True, index=True)
    cve_id = Column(String(20), unique=True, nullable=False)
    title = Column(String(500), nullable=False)
    severity = Column(String(20), nullable=False)
    description = Column(Text, nullable=False)
    affected_packages = Column(Text, nullable=False)
    published_at = Column(DateTime, nullable=False)
    exploited_status = Column(String(20), default="not_exploited")
    amended_day = Column(Integer, nullable=True)
    withdrawn_day = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    exposures = relationship("ExposureDB", back_populates="advisory")


class ReleaseDB(Base):
    __tablename__ = "releases"
    
    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    name = Column(String(100), nullable=False)
    version = Column(String(50), nullable=False)
    description = Column(String(1000), nullable=True)
    requires = Column(Text, nullable=True)  # JSON string storing requirements
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())
    
    team = relationship("TeamDB", back_populates="releases")


class ExposureDB(Base):
    __tablename__ = "exposures"
    
    id = Column(Integer, primary_key=True, index=True)
    deployment_id = Column(Integer, ForeignKey("deployments.id"), nullable=False)
    advisory_id = Column(Integer, ForeignKey("advisories.id"), nullable=False)
    package_name = Column(String(200), nullable=False)
    package_version = Column(String(50), nullable=False)
    ecosystem = Column(String(20), default="plain")
    advisory_severity = Column(String(20), nullable=False)
    exploited_status = Column(String(20), nullable=False)
    risk_score = Column(Float, nullable=False)
    via = Column(Text, nullable=True)  # JSON string storing top-level packages
    accepted_until = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=func.now())
    
    deployment = relationship("DeploymentDB", back_populates="exposures")
    advisory = relationship("AdvisoryDB", back_populates="exposures")


class PlanDB(Base):
    __tablename__ = "plans"
    
    id = Column(Integer, primary_key=True, index=True)
    team_id = Column(Integer, nullable=False)
    day = Column(DateTime, nullable=False)
    total_exposures = Column(Integer, nullable=False)
    open_exposures = Column(Integer, nullable=False)
    overdue_exposures = Column(Integer, nullable=False)
    exploited_open_exposures = Column(Integer, nullable=False)
    risk_score = Column(Float, nullable=False)
    slots = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=func.now())


class YankDB(Base):
    __tablename__ = "yanks"
    
    id = Column(Integer, primary_key=True, index=True)
    ecosystem = Column(String(20), nullable=False)
    package = Column(String(200), nullable=False)
    version = Column(String(50), nullable=False)
    day = Column(Integer, nullable=False)
    idempotency_key = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=func.now())


class FreezeDB(Base):
    __tablename__ = "freezes"
    
    id = Column(Integer, primary_key=True, index=True)
    deployment_id = Column(String(100), nullable=False)
    from_day = Column(Integer, nullable=False)
    until_day = Column(Integer, nullable=False)
    day = Column(Integer, nullable=False)
    idempotency_key = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=func.now())


class AcceptanceDB(Base):
    __tablename__ = "acceptances"
    
    id = Column(Integer, primary_key=True, index=True)
    deployment_id = Column(String(100), nullable=False)
    advisory_id = Column(Integer, ForeignKey("advisories.id"), nullable=False)
    day = Column(Integer, nullable=False)
    until = Column(Integer, nullable=False)
    accepted_until = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=func.now())
    
    advisory = relationship("AdvisoryDB")


def create_tables():
    Base.metadata.create_all(bind=engine)