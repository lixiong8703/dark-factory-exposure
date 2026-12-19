from typing import Tuple, List, Optional
import re
from enum import Enum
from dataclasses import dataclass


class Ecosystem(str, Enum):
    plain = "plain"
    wren = "wren"
    heron = "heron"
    crane = "crane"


@dataclass
class VersionComponents:
    major: int
    minor: int
    patch: int
    pre_release: Optional[str] = None
    build_metadata: Optional[str] = None
    epoch: Optional[int] = None
    suffix: Optional[str] = None
    upstream: Optional[str] = None
    revision: Optional[str] = None


class VersionParser:
    """Parse and compare versions for different ecosystems"""
    
    @staticmethod
    def parse_plain(version: str) -> VersionComponents:
        """Parse plain ecosystem version: MAJOR.MINOR.PATCH"""
        match = re.match(r'^(\d+)\.(\d+)\.(\d+)$', version)
        if not match:
            raise ValueError(f"Invalid plain version format: {version}")
        
        return VersionComponents(
            major=int(match.group(1)),
            minor=int(match.group(2)),
            patch=int(match.group(3))
        )
    
    @staticmethod
    def parse_wren(version: str) -> VersionComponents:
        """Parse wren ecosystem version: SemVer with pre-release and build metadata"""
        # Basic SemVer pattern: MAJOR.MINOR.PATCH[-PRERELEASE][+BUILD]
        match = re.match(r'^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$', version)
        if not match:
            raise ValueError(f"Invalid wren version format: {version}")
        
        return VersionComponents(
            major=int(match.group(1)),
            minor=int(match.group(2)),
            patch=int(match.group(3)),
            pre_release=match.group(4),
            build_metadata=match.group(5)
        )
    
    @staticmethod
    def parse_heron(version: str) -> VersionComponents:
        """Parse heron ecosystem version: epoch!release[suffix]"""
        match = re.match(r'^(\d+)!(\d+)(?:-([a|b|rc|post|dev]\d*))?$', version)
        if not match:
            raise ValueError(f"Invalid heron version format: {version}")
        
        return VersionComponents(
            epoch=int(match.group(1)),
            major=int(match.group(2)),  # Use major field for release number
            minor=0,  # Not used in heron
            patch=0,  # Not used in heron
            suffix=match.group(3)
        )
    
    @staticmethod
    def parse_crane(version: str) -> VersionComponents:
        """Parse crane ecosystem version: epoch:upstream[-revision]"""
        match = re.match(r'^(\d+):([a-zA-Z0-9\-_.+]+)(?:-([0-9]+))?$', version)
        if not match:
            raise ValueError(f"Invalid crane version format: {version}")
        
        return VersionComponents(
            epoch=int(match.group(1)),
            upstream=match.group(2),
            revision=match.group(3),
            major=0, minor=0, patch=0
        )
    
    @staticmethod
    def parse(ecosystem: Ecosystem, version: str) -> VersionComponents:
        """Parse version based on ecosystem"""
        if ecosystem == Ecosystem.plain:
            return VersionParser.parse_plain(version)
        elif ecosystem == Ecosystem.wren:
            return VersionParser.parse_wren(version)
        elif ecosystem == Ecosystem.heron:
            return VersionParser.parse_heron(version)
        elif ecosystem == Ecosystem.crane:
            return VersionParser.parse_crane(version)
        else:
            raise ValueError(f"Unknown ecosystem: {ecosystem}")
    
    @staticmethod
    def compare_plain(v1: VersionComponents, v2: VersionComponents) -> int:
        """Compare plain versions: MAJOR.MINOR.PATCH"""
        if v1.major != v2.major:
            return v1.major - v2.major
        if v1.minor != v2.minor:
            return v1.minor - v2.minor
        return v1.patch - v2.patch
    
    @staticmethod
    def compare_wren(v1: VersionComponents, v2: VersionComponents) -> int:
        """Compare wren versions: SemVer with pre-release support"""
        # First compare core version numbers
        core_cmp = VersionParser.compare_plain(v1, v2)
        if core_cmp != 0:
            return core_cmp
        
        # If core versions are equal, compare pre-release versions
        if v1.pre_release is None and v2.pre_release is None:
            return 0
        elif v1.pre_release is None:
            return 1  # No pre-release is higher than pre-release
        elif v2.pre_release is None:
            return -1  # Pre-release is lower than no pre-release
        else:
            # Compare pre-release versions
            return VersionParser._compare_pre_release(v1.pre_release, v2.pre_release)
    
    @staticmethod
    def compare_heron(v1: VersionComponents, v2: VersionComponents) -> int:
        """Compare heron versions: epoch!release[suffix]"""
        # First compare epoch
        if v1.epoch != v2.epoch:
            return v1.epoch - v2.epoch
        
        # Then compare release number (stored in major)
        if v1.major != v2.major:
            return v1.major - v2.major
        
        # Finally compare suffixes
        if v1.suffix is None and v2.suffix is None:
            return 0
        elif v1.suffix is None:
            return 1  # No suffix is higher
        elif v2.suffix is None:
            return -1  # Suffix is lower
        else:
            return VersionParser._compare_heron_suffix(v1.suffix, v2.suffix)
    
    @staticmethod
    def compare_crane(v1: VersionComponents, v2: VersionComponents) -> int:
        """Compare crane versions: epoch:upstream[-revision]"""
        # First compare epoch
        if v1.epoch != v2.epoch:
            return v1.epoch - v2.epoch
        
        # Then compare upstream (lexicographical)
        if v1.upstream != v2.upstream:
            return -1 if v1.upstream < v2.upstream else 1
        
        # Finally compare revision if present
        if v1.revision is None and v2.revision is None:
            return 0
        elif v1.revision is None:
            return 1  # No revision is higher
        elif v2.revision is None:
            return -1  # Revision is lower
        else:
            return int(v1.revision) - int(v2.revision)
    
    @staticmethod
    def compare(ecosystem: Ecosystem, v1: str, v2: str) -> int:
        """Compare two versions within the same ecosystem"""
        parsed_v1 = VersionParser.parse(ecosystem, v1)
        parsed_v2 = VersionParser.parse(ecosystem, v2)
        
        if ecosystem == Ecosystem.plain:
            return VersionParser.compare_plain(parsed_v1, parsed_v2)
        elif ecosystem == Ecosystem.wren:
            return VersionParser.compare_wren(parsed_v1, parsed_v2)
        elif ecosystem == Ecosystem.heron:
            return VersionParser.compare_heron(parsed_v1, parsed_v2)
        elif ecosystem == Ecosystem.crane:
            return VersionParser.compare_crane(parsed_v1, parsed_v2)
        else:
            raise ValueError(f"Unknown ecosystem: {ecosystem}")
    
    @staticmethod
    def _compare_pre_release(pre1: str, pre2: str) -> int:
        """Compare pre-release versions (wren ecosystem)"""
        pre1_parts = pre1.split('.')
        pre2_parts = pre2.split('.')
        
        for i in range(min(len(pre1_parts), len(pre2_parts))):
            pre1_part = pre1_parts[i]
            pre2_part = pre2_parts[i]
            
            # Check if parts are numeric
            pre1_numeric = pre1_part.isdigit()
            pre2_numeric = pre2_part.isdigit()
            
            if pre1_numeric and pre2_numeric:
                num1 = int(pre1_part)
                num2 = int(pre2_part)
                if num1 != num2:
                    return num1 - num2
            elif pre1_numeric and not pre2_numeric:
                return -1  # Numeric identifiers have lower precedence than non-numeric
            elif not pre1_numeric and pre2_numeric:
                return 1   # Non-numeric identifiers have higher precedence than numeric
            else:
                # Both are non-numeric, compare lexicographically
                if pre1_part != pre2_part:
                    return -1 if pre1_part < pre2_part else 1
        
        # If we get here, all common parts are equal
        return len(pre1_parts) - len(pre2_parts)
    
    @staticmethod
    def _compare_heron_suffix(suffix1: str, suffix2: str) -> int:
        """Compare heron suffixes"""
        suffix_order = {'a': 0, 'b': 1, 'rc': 2, 'post': 3, 'dev': 4}
        
        # Extract suffix type and number
        match1 = re.match(r'([a|b|rc|post|dev])(\d*)', suffix1)
        match2 = re.match(r'([a|b|rc|post|dev])(\d*)', suffix2)
        
        if not match1 or not match2:
            return 0
        
        type1, num1 = match1.groups()
        type2, num2 = match2.groups()
        
        # Compare suffix types
        if type1 != type2:
            return suffix_order[type1] - suffix_order[type2]
        
        # Compare suffix numbers
        num1_int = int(num1) if num1 else 0
        num2_int = int(num2) if num2 else 0
        
        return num1_int - num2_int