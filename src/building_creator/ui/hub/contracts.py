"""Shared read-only UI contracts for selection intent routing and draft banners.

Panels and cards consume these plain immutable dataclasses during draw() without
mutating Blender state or Blueprint/Environment documents.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BreadcrumbItem:
    """One coarse-to-fine zoom level in the top navigation bar."""
    level: str  # 'SCENE' | 'VILLAGE' | 'DOMAIN' | 'BUILDING' | 'PART'
    label_ko: str
    label_en: str
    icon: str = 'NONE'
    target_action: str = ''  # e.g. 'ZOOM_SCENE', 'ZOOM_VILLAGE', 'ZOOM_BUILDING', 'ZOOM_PART'
    target_id: str = ''


@dataclass(frozen=True)
class SmartFixOption:
    """One-click actionable remedy offered when a preview or rule is blocked."""
    fix_id: str
    label_ko: str
    label_en: str
    icon: str = 'TOOL_SETTINGS'
    target_id: str = ''


@dataclass(frozen=True)
class DraftStatus:
    """Unified read-only snapshot of any active preview draft across subsystems."""
    active: bool = False
    domain: str = ''
    title_ko: str = ''
    title_en: str = ''
    blocked: bool = False
    friendly_reason_ko: str = ''
    friendly_reason_en: str = ''
    raw_reasons: tuple[str, ...] = ()
    apply_operator: str = ''
    apply_kwargs: dict[str, Any] = field(default_factory=dict)
    cancel_operator: str = ''
    cancel_kwargs: dict[str, Any] = field(default_factory=dict)
    smart_fixes: tuple[SmartFixOption, ...] = ()


@dataclass(frozen=True)
class SelectionContext:
    """Authoritative read-only classification of what the user clicked in View3D.

    Supported `kind` values:
    - 'EMPTY_SCENE': No environment, no city, no standalone building yet (Step 0)
    - 'WORLD_OVERVIEW': Environment/city exists, nothing specific selected
    - 'TERRAIN': Ground / terrain mesh clicked
    - 'VEGETATION': Scatter / plant clicked
    - 'REGION': Region polygon annotation clicked
    - 'ROAD': Road mesh clicked
    - 'JUNCTION': Road intersection clicked
    - 'CROSSING': Pedestrian crossing clicked
    - 'BRIDGE': Road or pedestrian bridge clicked
    - 'PARCEL': Parcel boundary or site clicked
    - 'YARD': Paved/service yard clicked
    - 'CULTIVATION': Farmland / crop parcel clicked
    - 'FENCE': Parcel or shared fence / gate clicked
    - 'FACILITY': Streetlight, bench, road sign, vending machine clicked
    - 'POLE': Utility pole (KR/JP) clicked
    - 'WIRE': Overhead power/telecom wire curve clicked
    - 'WATER': River/stream water network clicked
    - 'COAST': Sea/beach coast surface clicked
    - 'CITY_BUILDING': Placed building in city/village clicked
    - 'STANDALONE_BUILDING': Standalone authored building clicked
    - 'BUILDING_PART': Specific window/door/wall/roof/foliage component clicked
    """
    kind: str
    title_ko: str
    title_en: str
    subtitle_ko: str
    subtitle_en: str
    icon: str = 'OBJECT_DATA'
    breadcrumbs: tuple[BreadcrumbItem, ...] = ()
    ids: dict[str, str] = field(default_factory=dict)
    shared_count: int = 0
    scope_ready: bool = True
    scope_mode: str = 'STANDALONE'  # 'ONE' | 'ALL' | 'STANDALONE' | 'UNSET'
    smart_fixes: tuple[SmartFixOption, ...] = ()


def wrap_text(container, text: str, region_width: int = 280) -> None:
    """Word-aware Korean/English multi-line label wrapper without orphan punctuation."""
    if not text:
        return
    limit = max(20, int((region_width - 52) / 6.6))
    for paragraph in str(text).splitlines():
        words = paragraph.split(' ')
        line = ''
        width = 0
        for word in words:
            if not word:
                continue
            w_len = sum(2 if ord(ch) > 127 else 1 for ch in word)
            sep_len = 1 if line else 0
            if line and width + sep_len + w_len > limit:
                container.label(text=line)
                line = word
                width = w_len
            else:
                line = f'{line} {word}' if line else word
                width += sep_len + w_len
        if line:
            container.label(text=line)
