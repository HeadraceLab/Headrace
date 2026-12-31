"""
Enforcement status - what enforcement_status, enforcement_config and the Python API report about the enforcement
layer: the rules in effect, the configuration file, and when safe_write blocks

Split out of enforcement.py (an EnforcementLayer mixin).
"""

import os
from pathlib import Path

from .project_place import contains
from typing import Dict, Optional


class _EnforcementStatus:
    """The status of the enforcement layer (an EnforcementLayer mixin)"""

    def get_status(self) -> Dict:
        """Enforcement layer status: the rules in effect (name, check timing, threshold, whether blocking) and the
        configuration file used (relative path when inside the project); the project directory as an absolute path
        (A8.19: also when HEADRACE_PROJECT is relative, such as `.`)"""
        return {
            "enabled": bool(getattr(self, "enabled", True)),
            "project_path": os.path.abspath(self.project_path),
            "rules_count": len(self.rules),
            "rules": [
                {
                    "name": r.name,
                    "type": r.check_type,
                    "threshold": r.threshold,
                    "blocking": r.blocking,
                }
                for r in self.rules
            ],
            "config_path": self._display_path(self.config_path),
        }
    
    def _display_path(self, path: Optional[str]) -> Optional[str]:
        """Path for output: relative when inside the project"""
        if not path:
            return path
        root = Path(os.path.abspath(self.project_path))
        try:
            return Path(os.path.abspath(path)).relative_to(root).as_posix()
        except ValueError:
            pass
        try:  # the real path in the project (project_place.contains, K2)
            judged = contains(os.path.realpath(root), os.path.realpath(path))
        except (ValueError, OSError):
            return str(path)
        return judged.rel if judged.inside else str(path)
