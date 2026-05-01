from __future__ import annotations

from datetime import timedelta, timezone

from fastapi import WebSocket
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import DEFAULT_LOW_BATTERY_THRESHOLD, DEFAULT_OFFLINE_MINUTES
from app.models import (
    AlertRecord,
    Device,
    OperationLog,
    SystemSetting,
    Task,
    TelemetryRecord,
    User,
    utc_now,
)


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.active_connections.discard(websocket)

    async def broadcast_json(self, payload: dict) -> None:
        stale_connections: list[WebSocket] = []
        for websocket in self.active_connections:
            try:
                await websocket.send_json(payload)
            except Exception:
                stale_connections.append(websocket)
        for websocket in stale_connections:
            self.disconnect(websocket)


manager = ConnectionManager()
APP_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def normalize_datetime(value):
    if value is None:
        return None
    if getattr(value, "tzinfo", None):
        return value.astimezone(APP_TZ).replace(tzinfo=None)
    return value


def get_setting(db: Session, key: str, default_value: str) -> str:
    setting = db.get(SystemSetting, key)
    return setting.value if setting else default_value


def low_battery_threshold(db: Session) -> float:
    return float(get_setting(db, "low_battery_threshold", DEFAULT_LOW_BATTERY_THRESHOLD))


def offline_minutes_threshold(db: Session) -> int:
    return int(get_setting(db, "offline_minutes", DEFAULT_OFFLINE_MINUTES))


def log_operation(
    db: Session,
    user: User | None,
    action: str,
    target_type: str,
    target_id: str,
    detail: str,
) -> None:
    db.add(
        OperationLog(
            user_id=user.id if user else None,
            username=user.username if user else "system",
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail,
        )
    )
    db.commit()


def create_alert_once(
    db: Session,
    *,
    task_id: int | None,
    device_id: int | None,
    alert_type: str,
    level: str,
    message: str,
) -> AlertRecord | None:
    stmt = (
        select(AlertRecord)
        .where(AlertRecord.task_id == task_id)
        .where(AlertRecord.device_id == device_id)
        .where(AlertRecord.alert_type == alert_type)
        .where(AlertRecord.status != "RESOLVED")
    )
    existing = db.execute(stmt).scalar_one_or_none()
    if existing:
        return None
    alert = AlertRecord(
        task_id=task_id,
        device_id=device_id,
        alert_type=alert_type,
        level=level,
        message=message,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def resolve_open_alerts(
    db: Session,
    *,
    task_id: int | None,
    device_id: int | None,
    alert_type: str,
) -> None:
    stmt = (
        select(AlertRecord)
        .where(AlertRecord.task_id == task_id)
        .where(AlertRecord.device_id == device_id)
        .where(AlertRecord.alert_type == alert_type)
        .where(AlertRecord.status != "RESOLVED")
    )
    alerts = db.execute(stmt).scalars().all()
    changed = False
    for alert in alerts:
        alert.status = "RESOLVED"
        alert.resolved_at = utc_now()
        if not alert.resolution_notes:
            alert.resolution_notes = "系统自动恢复"
        changed = True
    if changed:
        db.commit()


def evaluate_telemetry_alerts(db: Session, telemetry: TelemetryRecord) -> list[AlertRecord]:
    created_alerts: list[AlertRecord] = []
    threshold = low_battery_threshold(db)

    if telemetry.battery_level <= threshold:
        alert = create_alert_once(
            db,
            task_id=telemetry.task_id,
            device_id=telemetry.device_id,
            alert_type="LOW_BATTERY",
            level="HIGH",
            message=f"设备电量低于阈值，当前电量 {telemetry.battery_level:.1f}%",
        )
        if alert:
            created_alerts.append(alert)
    else:
        resolve_open_alerts(
            db,
            task_id=telemetry.task_id,
            device_id=telemetry.device_id,
            alert_type="LOW_BATTERY",
        )

    anomaly_messages: list[str] = []
    if not (-180 <= telemetry.longitude <= 180 and -90 <= telemetry.latitude <= 90):
        anomaly_messages.append("定位坐标超出合法范围")
    if not (0 <= telemetry.humidity <= 100):
        anomaly_messages.append("湿度数据超出合法范围")
    if telemetry.pressure <= 0:
        anomaly_messages.append("气压数据异常")
    if not (-100 <= telemetry.temperature <= 80):
        anomaly_messages.append("温度数据超出合理范围")

    if anomaly_messages:
        alert = create_alert_once(
            db,
            task_id=telemetry.task_id,
            device_id=telemetry.device_id,
            alert_type="DATA_ANOMALY",
            level="MEDIUM",
            message="；".join(anomaly_messages),
        )
        if alert:
            created_alerts.append(alert)
    else:
        resolve_open_alerts(
            db,
            task_id=telemetry.task_id,
            device_id=telemetry.device_id,
            alert_type="DATA_ANOMALY",
        )

    resolve_open_alerts(
        db,
        task_id=telemetry.task_id,
        device_id=telemetry.device_id,
        alert_type="OFFLINE",
    )
    return created_alerts


def refresh_offline_alerts(db: Session) -> None:
    threshold_minutes = offline_minutes_threshold(db)
    offline_before = utc_now() - timedelta(minutes=threshold_minutes)
    devices = db.execute(select(Device)).scalars().all()
    changed = False

    for device in devices:
        if not device.current_task_id or not device.is_active:
            continue
        last_reported_at = normalize_datetime(device.last_reported_at)
        if not last_reported_at or last_reported_at < offline_before:
            if device.status != "OFFLINE":
                device.status = "OFFLINE"
                changed = True
            create_alert_once(
                db,
                task_id=device.current_task_id,
                device_id=device.id,
                alert_type="OFFLINE",
                level="HIGH",
                message=f"设备 {device.device_code} 超过 {threshold_minutes} 分钟未上报数据",
            )
        else:
            if device.status != "ONLINE":
                device.status = "ONLINE"
                changed = True
            resolve_open_alerts(
                db,
                task_id=device.current_task_id,
                device_id=device.id,
                alert_type="OFFLINE",
            )
    if changed:
        db.commit()


def build_dashboard_summary(db: Session) -> dict:
    refresh_offline_alerts(db)
    running_tasks = db.execute(select(Task).where(Task.status == "RUNNING")).scalars().all()
    total_devices = db.execute(select(func.count(Device.id))).scalar_one()
    online_devices = db.execute(
        select(func.count(Device.id)).where(Device.status == "ONLINE")
    ).scalar_one()
    unresolved_alerts = db.execute(
        select(func.count(AlertRecord.id)).where(AlertRecord.status != "RESOLVED")
    ).scalar_one()
    latest_records = db.execute(
        select(TelemetryRecord).order_by(TelemetryRecord.reported_at.desc()).limit(10)
    ).scalars().all()
    recent_alerts = db.execute(
        select(AlertRecord).order_by(AlertRecord.triggered_at.desc()).limit(10)
    ).scalars().all()

    return {
        "counts": {
            "running_tasks": len(running_tasks),
            "total_devices": total_devices,
            "online_devices": online_devices,
            "unresolved_alerts": unresolved_alerts,
        },
        "running_tasks": [
            {
                "id": task.id,
                "task_code": task.task_code,
                "task_name": task.task_name,
                "status": task.status,
            }
            for task in running_tasks
        ],
        "latest_records": [
            {
                "id": row.id,
                "task_id": row.task_id,
                "device_id": row.device_id,
                "reported_at": row.reported_at.isoformat(),
                "longitude": row.longitude,
                "latitude": row.latitude,
                "altitude": row.altitude,
                "speed": row.speed,
                "direction": row.direction,
                "temperature": row.temperature,
                "humidity": row.humidity,
                "pressure": row.pressure,
                "battery_level": row.battery_level,
                "signal_strength": row.signal_strength,
            }
            for row in latest_records
        ],
        "recent_alerts": [
            {
                "id": alert.id,
                "task_id": alert.task_id,
                "device_id": alert.device_id,
                "alert_type": alert.alert_type,
                "level": alert.level,
                "message": alert.message,
                "status": alert.status,
                "triggered_at": alert.triggered_at.isoformat(),
            }
            for alert in recent_alerts
        ],
    }


def export_rows_to_csv(headers: list[str], rows: list[list[object]]) -> str:
    lines = [",".join(headers)]
    for row in rows:
        cells = []
        for cell in row:
            text = "" if cell is None else str(cell)
            escaped = text.replace('"', '""')
            if "," in escaped or "\n" in escaped or '"' in text:
                escaped = f'"{escaped}"'
            cells.append(escaped)
        lines.append(",".join(cells))
    return "\n".join(lines)
