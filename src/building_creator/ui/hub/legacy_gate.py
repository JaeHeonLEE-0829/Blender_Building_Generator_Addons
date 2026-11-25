"""Non-destructive visibility gate for legacy fine-grained sidebar panels.

In default 'GUIDED' mode, the unified `BC_PT_hub` panel owns the sidebar so new
users never face 24 separate panels at once. Switching `bc_settings.ui_mode` to
'CLASSIC' (or unregistering `BC_PT_hub` in isolated legacy UI acceptance tests)
restores every legacy panel without altering its class identity or draw logic.
"""
from __future__ import annotations

from typing import Any
import bpy

_ORIGINAL_POLLS: dict[type, Any] = {}


def should_show_legacy_panel(context) -> bool:
    hub_cls = getattr(bpy.types, 'BC_PT_hub', None)
    if hub_cls is None or not getattr(hub_cls, 'is_registered', True):
        return True
    scene = getattr(context, 'scene', None)
    settings = getattr(scene, 'bc_settings', None) if scene is not None else None
    if settings is None:
        return True
    return getattr(settings, 'ui_mode', 'GUIDED') == 'CLASSIC'


def gate_legacy_panel(cls: type) -> type:
    if cls in _ORIGINAL_POLLS:
        return cls
    raw_poll = cls.__dict__.get('poll')
    original_fn = raw_poll.__func__ if isinstance(raw_poll, classmethod) else None
    _ORIGINAL_POLLS[cls] = raw_poll

    @classmethod
    def _gated_poll(panel_cls, context):
        if not should_show_legacy_panel(context):
            return False
        if original_fn is not None:
            return original_fn(panel_cls, context)
        return context.region is not None and context.region.type == 'UI'

    cls.poll = _gated_poll
    return cls


def ungate_all_legacy_panels() -> None:
    for cls, raw_poll in list(_ORIGINAL_POLLS.items()):
        if raw_poll is None:
            if 'poll' in cls.__dict__:
                delattr(cls, 'poll')
        else:
            cls.poll = raw_poll
    _ORIGINAL_POLLS.clear()
