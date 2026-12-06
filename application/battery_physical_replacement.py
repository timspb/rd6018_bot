"""Explicit physical battery replacement through existing registry and START owner.

A corrected card keeps its instance_id. A deliberately replaced specimen gets
a new instance_id, so archived D01/SG/D18/recovery evidence is never silently
attributed to it. No hardware commands, second database or confirmation layer.
"""
from __future__ import annotations

from battery_registry import get_battery, upsert_battery


async def replace_registered_physical_battery(app, battery_id: str, *,
                                              now_s: float):
    if not isinstance(battery_id,str) or not battery_id.strip():
        raise ValueError("Укажите ID существующей АКБ.")
    from application.execution_port_factory import get_or_create_execution_port
    port=get_or_create_execution_port(app)
    lock=port._guard_owner_lock
    if lock is None:
        raise RuntimeError("Не найден штатный владелец START.")
    # The canonical START lock also serializes physical specimen replacement:
    # a new START cannot bind the same registry card in between reads/writes.
    async with lock:
        controller=app.charge_controller
        cursor=getattr(controller,"_research_sequence_cursor",None)
        if (controller.is_active or
                cursor is not None and not cursor.halted
                and cursor.position<len(cursor.plan.steps)):
            raise ValueError("Завершите текущую программу перед заменой экземпляра АКБ.")
        previous=await get_battery(battery_id)
        if previous is None:
            raise ValueError("АКБ не зарегистрирована; используйте добавление АКБ.")
        await upsert_battery(previous.identity,updated_at=now_s,
                             replace_instance=True)
        changed=await get_battery(battery_id)
        if (changed is None or
                not changed.instance_id or
                changed.instance_id==previous.instance_id):
            raise RuntimeError("Не подтверждена смена физического экземпляра АКБ.")
        return changed


__all__=["replace_registered_physical_battery"]
