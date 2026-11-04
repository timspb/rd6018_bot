"""
charging_log.py — детальное логирование событий заряда в charging_history.log.
Формат: [ГГГГ-ММ-ДД ЧЧ:ММ:SS] | СТАДИЯ | V | I | T_ext | Ah | СОБЫТИЕ
"""
import logging
import os
import re
import shutil
import json
from datetime import datetime, timedelta
from typing import Any, Optional

from time_utils import format_datetime_user_tz

def _default_log_file() -> str:
    """Resolve persistent history from the explicit service state directory."""

    state_dir = os.getenv("RD6018_STATE_DIR", "").strip()
    return os.path.join(state_dir, "charging_history.log") if state_dir else "charging_history.log"


LOG_FILE = _default_log_file()
LOG_MAX_BYTES = 5 * 1024 * 1024  # 5 МБ
LOG_RETENTION_DAYS = 30  # хранить события не старше 30 дней
LOG_ROTATE_KEEP_ARCHIVES = 10

_charge_logger: logging.Logger = None


def _ensure_logger() -> logging.Logger:
    global _charge_logger
    if _charge_logger is None:
        _charge_logger = logging.getLogger("charging_history")
        _charge_logger.setLevel(logging.INFO)
        if not _charge_logger.handlers:
            h = logging.FileHandler(LOG_FILE, encoding="utf-8")
            h.setFormatter(logging.Formatter("%(message)s"))
            _charge_logger.addHandler(h)
        _charge_logger.propagate = False
    return _charge_logger


# Регулярка для извлечения даты из строки: [ГГГГ-ММ-ДД ЧЧ:ММ:SS]
_LOG_LINE_DATE_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\]")


def _event_from_log_line(line: str) -> str:
    parts = line.strip().split(" | ")
    return " | ".join(parts[6:]).strip() if len(parts) > 6 else ""


def _compact_value(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.2f}"
    if isinstance(value, (dict, list, tuple)):
        try:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            return str(value)
    return str(value)


def _append_meta(event: str, meta: Optional[dict[str, Any]] = None) -> str:
    if not meta:
        return event
    items = []
    for key, value in meta.items():
        items.append(f"{key}={_compact_value(value)}")
    if not items:
        return event
    return f"{event} | " + " | ".join(items)


def _find_current_session_start_idx(lines: list[str]) -> int:
    """Find the last real session start, not an internal V2 stage marker.

    V2 uses ``START | V2_*`` for internal stage entries such as authoritative
    handoff, desulfation and Mix.  Those are events inside the same charge
    session and must not hide the preceding AGM stages from the operator log.
    """
    last_start_idx = -1
    last_restore_idx = -1
    for idx, line in enumerate(lines):
        event = _event_from_log_line(line)
        if event.startswith("SESSION_START") or event.startswith("V2_START"):
            last_start_idx = idx
        elif event == "START" or (
            event.startswith("START | Емкость:")
            and "auto-restore" not in event.casefold()
        ):
            last_start_idx = idx
        elif event.startswith("SESSION_RESTORE") or event.startswith("RESTORE"):
            last_restore_idx = idx
    return last_start_idx if last_start_idx != -1 else last_restore_idx


def _extract_current_session_lines(lines: list[str]) -> list[str]:
    start_idx = _find_current_session_start_idx(lines)
    if start_idx == -1:
        return []
    session_lines = []
    for line in lines[start_idx:]:
        clean = line.rstrip("\n")
        if not clean:
            continue
        session_lines.append(clean + "\n")
    return session_lines


def _collapse_consecutive_events(events: list[str]) -> list[str]:
    """Схлопнуть подряд идущие одинаковые события, сохранив первую запись."""
    if not events:
        return events

    collapsed: list[str] = []
    last_signature: Optional[tuple[str, str, str, str, str, str, str]] = None
    last_index = -1
    repeat_count = 0

    def _flush() -> None:
        nonlocal repeat_count
        if last_index == -1:
            return
        if repeat_count > 1:
            parts = collapsed[last_index].split(" | ")
            if len(parts) > 6:
                parts[6] = f"{parts[6].strip()} (x{repeat_count})"
                collapsed[last_index] = " | ".join(parts)
        repeat_count = 0

    for event in events:
        parts = event.split(" | ")
        signature = tuple(parts[1:]) if len(parts) >= 7 else (event, "", "", "", "", "", "")
        if signature == last_signature:
            repeat_count += 1
            continue
        _flush()
        collapsed.append(event)
        last_signature = signature
        last_index = len(collapsed) - 1
        repeat_count = 1
    _flush()
    return collapsed


def _detach_log_file_handler(logger_obj: logging.Logger) -> Optional[logging.Handler]:
    handler_to_remove = None
    for h in logger_obj.handlers[:]:
        if getattr(h, "baseFilename", None) and LOG_FILE in str(h.baseFilename):
            handler_to_remove = h
            break
    if handler_to_remove:
        logger_obj.removeHandler(handler_to_remove)
        try:
            handler_to_remove.close()
        except Exception:
            pass
    return handler_to_remove


def _attach_log_file_handler_if_missing(logger_obj: logging.Logger) -> None:
    if not any(
        getattr(h, "baseFilename", None) and LOG_FILE in str(getattr(h, "baseFilename", ""))
        for h in logger_obj.handlers
    ):
        h = logging.FileHandler(LOG_FILE, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(message)s"))
        logger_obj.addHandler(h)


def _parse_log_line_date(line: str) -> Optional[datetime]:
    """Извлечь дату из строки лога. Возвращает None, если не удалось распарсить."""
    line = line.strip()
    if not line:
        return None
    m = _LOG_LINE_DATE_RE.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def trim_log_older_than_days(days: int = LOG_RETENTION_DAYS) -> int:
    """
    Удалить из charging_history.log строки старше указанного числа дней.
    Возвращает количество удалённых строк.
    Перед перезаписью файла хендлер логгера временно снимается и затем восстанавливается.
    """
    if not os.path.exists(LOG_FILE):
        return 0
    logger_obj = _ensure_logger()
    _detach_log_file_handler(logger_obj)

    cutoff = datetime.now() - timedelta(days=days)
    removed = 0
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        kept = []
        for line in lines:
            dt = _parse_log_line_date(line)
            if dt is None:
                kept.append(line)
                continue
            if dt >= cutoff:
                kept.append(line)
            else:
                removed += 1
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.writelines(kept)
    except Exception as e:
        logging.getLogger("rd6018").warning("trim_log_older_than_days failed: %s", e)
    finally:
        _attach_log_file_handler_if_missing(logger_obj)
    return removed


def rotate_if_needed(
    max_bytes: int = LOG_MAX_BYTES,
    keep_archives: int = LOG_ROTATE_KEEP_ARCHIVES,
    preserve_current_session: bool = True,
) -> bool:
    """
    Rotate event log by size.
    Preserves current charge session in fresh log to avoid losing active context.
    """
    if not os.path.exists(LOG_FILE):
        return False
    if os.path.getsize(LOG_FILE) <= max_bytes:
        return False

    logger_obj = _ensure_logger()
    _detach_log_file_handler(logger_obj)
    rd_logger = logging.getLogger("rd6018")

    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()

        preserved_lines = _extract_current_session_lines(lines) if preserve_current_session else []
        archive = f"{LOG_FILE}.{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"
        shutil.move(LOG_FILE, archive)

        with open(LOG_FILE, "w", encoding="utf-8") as f:
            if preserved_lines:
                f.writelines(preserved_lines)

        archives = sorted(
            [p for p in os.listdir(".") if p.startswith(f"{LOG_FILE}.") and p.endswith(".bak")],
            key=lambda p: os.path.getmtime(p),
            reverse=True,
        )
        for old in archives[keep_archives:]:
            try:
                os.remove(old)
            except OSError:
                pass

        rd_logger.info(
            "Rotated %s -> %s (preserved %d current-session lines)",
            LOG_FILE,
            archive,
            len(preserved_lines),
        )
        return True
    except Exception as ex:
        rd_logger.warning("rotate_if_needed failed: %s", ex)
        return False
    finally:
        _attach_log_file_handler_if_missing(logger_obj)


def log_event(
    stage: str,
    v: float,
    i: float,
    t_ext: float,
    ah: float,
    event: str,
    meta: Optional[dict[str, Any]] = None,
) -> None:
    """Записать событие в лог с пользовательским часовым поясом."""
    try:
        ts = format_datetime_user_tz(fmt="%Y-%m-%d %H:%M:%S")
    except Exception:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] | {stage:12} | {v:5.2f} | {i:5.2f} | {t_ext:5.1f} | {ah:6.2f} | {_append_meta(event, meta)}"
    _ensure_logger().info(line)



def log_mix_observer_transition(
    event: str, *, battery_id: str, mode: str,
    reason: str, hold_elapsed_s: float | None = None,
) -> None:
    """Append a D061 lifecycle event to the existing operator /logs journal.

    No fake U/I/T readings: unavailable fields are displayed as dashes.
    """
    try:
        ts = format_datetime_user_tz(fmt="%Y-%m-%d %H:%M:%S")
    except Exception:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    allowed = {
        "MIX_OBSERVER_STARTED", "MIX_DELTA_HOLD_STARTED",
        "MIX_OBSERVER_EXTERNAL_OFF", "MIX_OBSERVER_VERIFIED_OFF",
    }
    if event not in allowed:
        raise ValueError("unknown Mix lifecycle event")
    def clean(value: str) -> str:
        return str(value).replace("\n", " ").replace("\r", " ").replace("|", "/")
    details = [
        event, f"battery={clean(battery_id)}", f"mode={clean(mode)}",
        f"reason={clean(reason)}",
    ]
    if hold_elapsed_s is not None:
        details.append(f"hold_seconds={max(0.0, float(hold_elapsed_s)):.0f}")
    _ensure_logger().info(
        f"[{ts}] | {'Mix observer':12} | {'—':>5} | {'—':>5} | {'—':>5} | {'—':>6} | "
        + " | ".join(details)
    )


def log_verified_auto_stop(session_token: str) -> None:
    """Write a terminal AUTO event only after verified OFF and session retirement.

    The STOP owner has no validated final measurement tuple; show unavailable
    fields explicitly instead of forging zero-voltage/current/Ah values.
    """
    try:
        ts = format_datetime_user_tz(fmt="%Y-%m-%d %H:%M:%S")
    except Exception:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    token = str(session_token).replace("\\n", " ").replace("\\r", " ").replace("|", "/")
    _ensure_logger().info(
        f"[{ts}] | {'Idle':12} | {'—':>5} | {'—':>5} | {'—':>5} | {'—':>6} | "
        f"SESSION_STOP | reason=operator_verified_auto_stop | session={token} | output=verified_off"
    )


def _format_duration(seconds: float) -> str:
    """Форматировать длительность: Xч Yм или Xм."""
    if seconds < 60:
        return f"{int(seconds)}с"
    if seconds < 3600:
        return f"{int(seconds // 60)}м"
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    if m:
        return f"{h}ч {m}м"
    return f"{h}ч"


def log_stage_end(
    stage: str,
    v: float,
    i: float,
    t_ext: float,
    ah: float,
    time_sec: float,
    ah_on_stage: float,
    trigger: str,
    meta: Optional[dict[str, Any]] = None,
) -> None:
    """Записать завершение этапа: время на этапе, ёмкость, T, V, I, триггер."""
    try:
        ts = format_datetime_user_tz(fmt="%Y-%m-%d %H:%M:%S")
    except Exception:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    time_str = _format_duration(time_sec)
    event = (
        f"END | Время: {time_str} | Ёмкость: {ah_on_stage:.2f} Ач | "
        f"T: {t_ext:.1f}°C | V: {v:.2f}В | I: {i:.2f}А | Триггер: {trigger}"
    )
    line = f"[{ts}] | {stage:12} | {v:5.2f} | {i:5.2f} | {t_ext:5.1f} | {ah:6.2f} | {_append_meta(event, meta)}"
    _ensure_logger().info(line)


def log_checkpoint(stage: str, v: float, i: float, t_ext: float, ah: float, meta: Optional[dict[str, Any]] = None) -> None:
    """Контрольная точка (каждые 10 мин)."""
    log_event(stage, v, i, t_ext, ah, "CHECKPOINT", meta=meta)


def log_session_header(
    kind: str,
    stage: str,
    v: float,
    i: float,
    t_ext: float,
    ah: float,
    profile: str,
    capacity_ah: int,
    rules: str,
    meta: Optional[dict[str, Any]] = None,
) -> None:
    """Записать компактную шапку сессии с ключевыми правилами и ограничениями."""
    header_meta = {
        "kind": kind,
        "profile": profile,
        "capacity_ah": capacity_ah,
        "rules": rules,
    }
    if meta:
        header_meta.update(meta)
    log_event(stage, v, i, t_ext, ah, f"SESSION_{kind.upper()}", meta=header_meta)


def clear_event_logs() -> None:
    """
    v2.7: Больше НЕ очищает файл журнала.

    История всех зарядов должна сохраняться в charging_history.log для последующего анализа.
    Очистка логов для пользователя теперь реализуется фильтрацией по текущей сессии
    (см. get_recent_events), поэтому эта функция оставлена только для обратной совместимости.
    """
    # Ничего не делаем умышленно.
    return None


def get_recent_events(limit: int = 50) -> list:
    """
    Получить последние N значимых событий текущей сессии из лога.
    Граница сессии определяется по последнему START/RESTORE.
    """
    if not os.path.exists(LOG_FILE):
        return []
    
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = f.readlines()
        
        start_idx = _find_current_session_start_idx(lines)

        if start_idx != -1:
            session_lines = lines[start_idx:]
        else:
            session_lines = lines
        
        # Фильтруем значимые события (не CHECKPOINT)
        significant_events = []
        for line in session_lines:
            line = line.strip()
            if line and "CHECKPOINT" not in line:
                significant_events.append(line)

        significant_events = _collapse_consecutive_events(significant_events)
        return significant_events[-limit:] if significant_events else []
    except Exception:
        return []
