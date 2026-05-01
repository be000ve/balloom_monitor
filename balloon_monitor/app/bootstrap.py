from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DEFAULT_LOW_BATTERY_THRESHOLD, DEFAULT_OFFLINE_MINUTES
from app.database import Base, SessionLocal, engine
from app.models import AlertRecord, AuthToken, Device, OperationLog, SystemSetting, Task, TelemetryRecord, User, utc_now
from app.security import hash_password


def init_database() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_default_users(db)
        ensure_default_settings(db)
        ensure_demo_data(db)
        migrate_demo_timezone_data(db)


def ensure_default_users(db: Session) -> None:
    users = db.execute(select(User)).scalars().all()
    if users:
        return

    db.add_all(
        [
            User(
                username="admin",
                full_name="系统管理员",
                password_hash=hash_password("Admin@123"),
                role="ADMIN",
            ),
            User(
                username="operator",
                full_name="监测操作员",
                password_hash=hash_password("Operator@123"),
                role="OPERATOR",
            ),
            User(
                username="viewer",
                full_name="只读用户",
                password_hash=hash_password("Viewer@123"),
                role="VIEWER",
            ),
        ]
    )
    db.commit()


def ensure_default_settings(db: Session) -> None:
    defaults = {
        "low_battery_threshold": ("低电量告警阈值（%）", DEFAULT_LOW_BATTERY_THRESHOLD),
        "offline_minutes": ("离线告警阈值（分钟）", DEFAULT_OFFLINE_MINUTES),
    }
    created = False
    for key, (description, value) in defaults.items():
        if not db.get(SystemSetting, key):
            db.add(SystemSetting(key=key, value=value, description=description))
            created = True
    if created:
        db.commit()


def ensure_demo_data(db: Session) -> None:
    has_task = db.execute(select(Task)).scalar_one_or_none()
    has_device = db.execute(select(Device)).scalar_one_or_none()
    if has_task or has_device:
        return

    task = Task(
        task_code="TASK-001",
        task_name="探空气球演示任务",
        balloon_code="BAL-20260327-01",
        payload_code="PAYLOAD-DEMO-01",
        operator_name="系统演示",
        status="RUNNING",
        start_time=utc_now() - timedelta(minutes=15),
        notes="系统初始化演示数据",
    )
    device = Device(
        device_code="DEV-001",
        device_name="主遥测终端",
        device_model="TM-1000",
        communication_type="HTTP",
        status="ONLINE",
        is_active=True,
        current_task=task,
    )
    db.add_all([task, device])
    db.commit()
    db.refresh(task)
    db.refresh(device)

    base_lat = 31.2304
    base_lng = 121.4737
    for index in range(15):
        record_time = utc_now() - timedelta(minutes=15 - index)
        telemetry = TelemetryRecord(
            task_id=task.id,
            device_id=device.id,
            reported_at=record_time,
            longitude=base_lng + index * 0.004,
            latitude=base_lat + index * 0.002,
            altitude=300 + index * 180,
            speed=14 + index * 0.9,
            direction=75 + index * 2,
            temperature=18 - index * 0.5,
            humidity=62 - index * 0.7,
            pressure=1002 - index * 6,
            battery_level=96 - index * 2,
            signal_strength=85 - index,
            raw_payload=f"demo-payload-{index + 1}",
        )
        db.add(telemetry)
        device.last_reported_at = record_time
        device.last_signal_strength = telemetry.signal_strength
    db.commit()


def shift_hours(value, hours: int):
    return value + timedelta(hours=hours) if value else None


def migrate_demo_timezone_data(db: Session) -> None:
    marker = db.get(SystemSetting, "timezone_data_version")
    if marker:
        return

    demo_task = db.execute(
        select(Task).where(Task.notes == "系统初始化演示数据")
    ).scalar_one_or_none()

    if demo_task and demo_task.start_time and (utc_now() - demo_task.start_time) > timedelta(hours=4):
        shift = 8
        for user in db.execute(select(User)).scalars().all():
            user.created_at = shift_hours(user.created_at, shift)
            user.updated_at = shift_hours(user.updated_at, shift)

        for task in db.execute(select(Task)).scalars().all():
            task.start_time = shift_hours(task.start_time, shift)
            task.end_time = shift_hours(task.end_time, shift)
            task.created_at = shift_hours(task.created_at, shift)
            task.updated_at = shift_hours(task.updated_at, shift)

        for device in db.execute(select(Device)).scalars().all():
            device.last_reported_at = shift_hours(device.last_reported_at, shift)
            device.created_at = shift_hours(device.created_at, shift)
            device.updated_at = shift_hours(device.updated_at, shift)

        for telemetry in db.execute(select(TelemetryRecord)).scalars().all():
            telemetry.reported_at = shift_hours(telemetry.reported_at, shift)
            telemetry.created_at = shift_hours(telemetry.created_at, shift)

        for alert in db.execute(select(AlertRecord)).scalars().all():
            alert.triggered_at = shift_hours(alert.triggered_at, shift)
            alert.resolved_at = shift_hours(alert.resolved_at, shift)

        for log in db.execute(select(OperationLog)).scalars().all():
            log.created_at = shift_hours(log.created_at, shift)

        for token in db.execute(select(AuthToken)).scalars().all():
            token.created_at = shift_hours(token.created_at, shift)
            token.expires_at = shift_hours(token.expires_at, shift)

        db.commit()

    db.add(
        SystemSetting(
            key="timezone_data_version",
            value="local_shanghai_v1",
            description="时区数据迁移版本标记",
        )
    )
    db.commit()
