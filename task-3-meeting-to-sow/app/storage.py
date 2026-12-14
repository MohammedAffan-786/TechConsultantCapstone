from __future__ import annotations

import json
from pathlib import Path
from app.config import settings
from app.models import SOWProject


class ProjectStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings.data_path

    def list_projects(self) -> list[SOWProject]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return [SOWProject.model_validate(item) for item in raw]
        except Exception:
            return []

    def get_project(self, project_id: str) -> SOWProject | None:
        for p in self.list_projects():
            if p.id == project_id:
                return p
        return None

    def save_project(self, project: SOWProject) -> None:
        projects = self.list_projects()
        idx = next((i for i, p in enumerate(projects) if p.id == project.id), None)
        if idx is not None:
            projects[idx] = project
        else:
            projects.insert(0, project)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps([p.model_dump() for p in projects], indent=2),
            encoding="utf-8",
        )
        tmp.replace(self.path)
