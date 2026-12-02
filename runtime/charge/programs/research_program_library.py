"""Immutable D34 composition documents in the EXISTING recipe library tree.

Not a new journal, DB, executor, scheduler or actuator. The same canonical
RecipeLibrary/NativeRecipeDraftLibrary supply exact dependent revisions.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from .research_program_schema import (
    validate_research_program, pin_program_dependencies,
)


class ResearchProgramLibrary:
    def __init__(self, step_library, native_library):
        self.steps=step_library
        self.native=native_library
        # The existing recipe library remains the sole persistent recipe tree.
        self.root=step_library.root/"_programs"

    def _path(self,name,version):
        from .research_program_schema import _ID
        if type(name) is not str or _ID.fullmatch(name) is None:
            raise ValueError("invalid program id")
        if type(version) is not int or version<1:
            raise ValueError("invalid program version")
        return self.root/name/f"v{version}.json"

    def versions(self,name):
        folder=self._path(name,1).parent
        return tuple(sorted(int(p.stem[1:]) for p in folder.glob("v[0-9]*.json")
                            if p.stem[1:].isdigit()))

    def save(self,document):
        compiled=pin_program_dependencies(document,self.steps,self.native)
        path=self._path(compiled["id"],compiled["version"])
        previous=self.versions(compiled["id"])
        if compiled["version"]!=(previous[-1]+1 if previous else 1):
            raise ValueError("stale or skipped program revision")
        path.parent.mkdir(parents=True,exist_ok=True)
        payload=json.dumps(compiled,ensure_ascii=False,allow_nan=False,
                           sort_keys=True,indent=2)
        staged=None
        try:
            with tempfile.NamedTemporaryFile(
                "w",encoding="utf-8",dir=path.parent,
                prefix=".program-stage-",delete=False,
            ) as output:
                staged=Path(output.name)
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            os.link(staged,path)
            if os.name=="posix":
                fd=os.open(path.parent,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)
        return compiled

    def load(self,name,version,*,verify_dependencies=True):
        target=self._path(name,version)
        if target.is_symlink() or target.stat().st_size>512*1024:
            raise ValueError("invalid research program document")
        with target.open(encoding="utf-8") as handle:
            stored=json.load(handle)
        if set(stored)!={"id","version","battery_id","purpose","limits","stages","bindings"}:
            raise ValueError("invalid pinned program document")
        normalized=validate_research_program({
            k:v for k,v in stored.items() if k!="bindings"})
        if normalized["id"]!=name or normalized["version"]!=version:
            raise ValueError("program identity mismatch")
        if normalized!={k:v for k,v in stored.items() if k!="bindings"}:
            raise ValueError("program schema not canonical")
        if verify_dependencies:
            fresh=pin_program_dependencies(normalized,self.steps,self.native)
            if fresh["bindings"]!=stored["bindings"]:
                raise ValueError("pinned research recipe dependency changed")
        return stored


__all__=["ResearchProgramLibrary"]
