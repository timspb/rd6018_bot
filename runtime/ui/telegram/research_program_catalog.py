"""Battery-specific published D34 library browse, no new programme store.

Read-only projection of the SAME immutable pinned versions that START uses.
Paging is UI-only; no physical programme, version or treatment count cap.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from hashlib import sha256
from hmac import compare_digest

from runtime.charge.programs.research_program_library import ResearchProgramLibrary
from runtime.charge.programs.native_recipe_draft_library import NativeRecipeDraftLibrary


@dataclass(frozen=True)
class PublishedResearchProgram:
    program_id:str
    version:int
    battery_id:str
    purpose:str
    operations:tuple[str,...]


def published_for_battery(catalog,battery_id):
    if not isinstance(battery_id,str) or not battery_id:
        return ()
    store=ResearchProgramLibrary(
        catalog.library,NativeRecipeDraftLibrary(
            catalog.library.root.parent/"native_recipe_drafts"))
    if not store.root.is_dir():
        return ()
    results=[]
    for directory in store.root.iterdir():
        if not directory.is_dir() or directory.is_symlink():
            continue
        try:
            versions=store.versions(directory.name)
        except (ValueError,OSError,KeyError,TypeError):
            continue
        for version in versions:
            try:
                pinned=store.load(directory.name,version)
            except (ValueError,OSError,KeyError,TypeError):
                # An invalid publication is not an actuator grant; other
                # independently pinned historical revisions remain visible.
                continue
            if pinned["battery_id"]!=battery_id:
                continue
            results.append(PublishedResearchProgram(
                pinned["id"],version,pinned["battery_id"],
                pinned["purpose"],
                tuple(stage["operation"] for stage in pinned["stages"])))
    return tuple(sorted(results,key=lambda x:(x.program_id,x.version)))


def program_selection_token(program_id,version):
    """Stable short lookup for long published ID, NOT an authorization."""
    if type(program_id) is not str or type(version) is not int:
        raise ValueError("invalid pinned programme identity")
    return sha256(f"{program_id}:{version}".encode("utf-8")).hexdigest()[:20]


def program_for_token(catalog,battery_id,token):
    """Resolve the current original pinned record; reject collision/old ID."""
    if (type(token) is not str or len(token)!=20
            or any(c not in "0123456789abcdef" for c in token)):
        return None
    matches=tuple(program for program in published_for_battery(catalog,battery_id)
                  if compare_digest(
                      program_selection_token(program.program_id,program.version),
                      token))
    return matches[0] if len(matches)==1 else None


def page_for_battery(programs,page=0,*,per_page=6):
    if (type(page) is not int or page<0 or type(per_page) is not int
            or per_page<1 or per_page>12):
        raise ValueError("invalid bounded research browser page")
    total=ceil(len(programs)/per_page)
    if not total:
        return (),0,0
    selected=min(page,total-1)
    start=selected*per_page
    return tuple(programs[start:start+per_page]),selected,total


__all__=["PublishedResearchProgram","published_for_battery","page_for_battery",
         "program_selection_token","program_for_token"]
