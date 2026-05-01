from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AlertRecord, Device, OperationLog, SystemSetting, Task, TelemetryRecord, User, utc_now
from app.schemas import (
    AlertRead,
    AlertUpdate,
    DeviceAssignmentUpdate,
    DeviceCreate,
    DeviceRead,
    LoginRequest,
    OperationLogRead,
    PasswordResetRequest,
    SystemSettingRead,
    SystemSettingUpdate,
    TaskCreate,
    TaskRead,
    TaskStatusUpdate,
    TelemetryIngestRequest,
    TelemetryRead,
    TokenResponse,
    UserCreate,
    UserRead,
    UserUpdate,
)
from app.security import get_current_user, hash_password, issue_token, require_roles, verify_password
from app.services import build_dashboard_summary, evaluate_telemetry_alerts, export_rows_to_csv, log_operation, manager


router = APIRouter(prefix="/api", tags=["api"])
APP_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    stmt = select(User).where(User.username == payload.username)
    user = db.execute(stmt).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误。")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="当前账号已被禁用。")

    token = issue_token(db, user)
    log_operation(db, user, "LOGIN", "USER", str(user.id), "用户登录系统")
    return TokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.get("/auth/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)


@router.get("/users", response_model=list[UserRead])
def list_users(
    _: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[UserRead]:
    users = db.execute(select(User).order_by(User.created_at.desc())).scalars().all()
    return [UserRead.model_validate(user) for user in users]


@router.post("/users", response_model=UserRead)
def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserRead:
    existing = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在。")

    user = User(
        username=payload.username,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    log_operation(db, current_user, "CREATE_USER", "USER", str(user.id), f"创建用户 {user.username}")
    return UserRead.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    payload: UserUpdate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserRead:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在。")
    if current_user.id == user.id:
        if not payload.is_active:
            raise HTTPException(status_code=400, detail="不能禁用当前登录账号。")
        if payload.role != "ADMIN":
            raise HTTPException(status_code=400, detail="不能将当前登录管理员降级。")

    user.full_name = payload.full_name
    user.role = payload.role
    user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    log_operation(db, current_user, "UPDATE_USER", "USER", str(user.id), f"更新用户 {user.username}")
    return UserRead.model_validate(user)


@router.patch("/users/{user_id}/password", response_model=UserRead)
def reset_user_password(
    user_id: int,
    payload: PasswordResetRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserRead:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在。")
    user.password_hash = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    log_operation(db, current_user, "RESET_PASSWORD", "USER", str(user.id), f"重置用户 {user.username} 密码")
    return UserRead.model_validate(user)


@router.get("/dashboard/summary")
def dashboard_summary(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return build_dashboard_summary(db)


@router.get("/tasks", response_model=list[TaskRead])
def list_tasks(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskRead]:
    tasks = db.execute(select(Task).order_by(Task.created_at.desc())).scalars().all()
    return [TaskRead.model_validate(task) for task in tasks]


@router.post("/tasks", response_model=TaskRead)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> TaskRead:
    existing = db.execute(select(Task).where(Task.task_code == payload.task_code)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="任务编号已存在。")

    task = Task(
        task_code=payload.task_code,
        task_name=payload.task_name,
        balloon_code=payload.balloon_code,
        payload_code=payload.payload_code,
        operator_name=payload.operator_name,
        status=payload.status,
        notes=payload.notes,
        start_time=utc_now() if payload.status == "RUNNING" else None,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    log_operation(db, current_user, "CREATE_TASK", "TASK", str(task.id), f"创建任务 {task.task_code}")
    return TaskRead.model_validate(task)


@router.patch("/tasks/{task_id}/status", response_model=TaskRead)
def update_task_status(
    task_id: int,
    payload: TaskStatusUpdate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> TaskRead:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在。")
    task.status = payload.status
    if payload.status == "RUNNING" and not task.start_time:
        task.start_time = utc_now()
    if payload.status == "COMPLETED":
        task.end_time = utc_now()
    db.commit()
    db.refresh(task)
    log_operation(
        db,
        current_user,
        "UPDATE_TASK_STATUS",
        "TASK",
        str(task.id),
        f"更新任务状态为 {payload.status}",
    )
    return TaskRead.model_validate(task)


@router.get("/devices", response_model=list[DeviceRead])
def list_devices(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeviceRead]:
    devices = db.execute(select(Device).order_by(Device.created_at.desc())).scalars().all()
    return [DeviceRead.model_validate(device) for device in devices]


@router.post("/devices", response_model=DeviceRead)
def create_device(
    payload: DeviceCreate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> DeviceRead:
    existing = db.execute(select(Device).where(Device.device_code == payload.device_code)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="设备编号已存在。")

    device = Device(
        device_code=payload.device_code,
        device_name=payload.device_name,
        device_model=payload.device_model,
        communication_type=payload.communication_type,
        is_active=payload.is_active,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    log_operation(
        db,
        current_user,
        "CREATE_DEVICE",
        "DEVICE",
        str(device.id),
        f"创建设备 {device.device_code}",
    )
    return DeviceRead.model_validate(device)


@router.patch("/devices/{device_id}/assignment", response_model=DeviceRead)
def update_device_assignment(
    device_id: int,
    payload: DeviceAssignmentUpdate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> DeviceRead:
    device = db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="设备不存在。")
    if payload.task_id is not None:
        task = db.get(Task, payload.task_id)
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在。")
        device.current_task_id = task.id
    else:
        device.current_task_id = None
    db.commit()
    db.refresh(device)
    log_operation(
        db,
        current_user,
        "ASSIGN_DEVICE",
        "DEVICE",
        str(device.id),
        f"设备绑定任务 {payload.task_id}",
    )
    return DeviceRead.model_validate(device)


@router.post("/telemetry/ingest", response_model=TelemetryRead)
async def ingest_telemetry(payload: TelemetryIngestRequest, db: Session = Depends(get_db)) -> TelemetryRead:
    task = db.get(Task, payload.task_id)
    device = db.get(Device, payload.device_id)
    if not task or not device:
        raise HTTPException(status_code=404, detail="任务或设备不存在。")

    reported_at = (
        payload.reported_at.astimezone(APP_TZ).replace(tzinfo=None)
        if payload.reported_at.tzinfo
        else payload.reported_at
    )
    record = TelemetryRecord(
        task_id=payload.task_id,
        device_id=payload.device_id,
        reported_at=reported_at,
        longitude=payload.longitude,
        latitude=payload.latitude,
        altitude=payload.altitude,
        speed=payload.speed,
        direction=payload.direction,
        temperature=payload.temperature,
        humidity=payload.humidity,
        pressure=payload.pressure,
        battery_level=payload.battery_level,
        signal_strength=payload.signal_strength,
        raw_payload=payload.raw_payload,
    )
    device.last_reported_at = reported_at
    device.last_signal_strength = payload.signal_strength
    device.status = "ONLINE"
    if device.current_task_id != payload.task_id:
        device.current_task_id = payload.task_id
    if task.status == "PENDING":
        task.status = "RUNNING"
        task.start_time = task.start_time or utc_now()

    db.add(record)
    db.commit()
    db.refresh(record)
    evaluate_telemetry_alerts(db, record)

    payload_dict = TelemetryRead.model_validate(record).model_dump(mode="json")
    await manager.broadcast_json({"type": "telemetry", "payload": payload_dict})
    return TelemetryRead.model_validate(record)


@router.get("/telemetry/latest", response_model=list[TelemetryRead])
def latest_telemetry(
    task_id: int | None = None,
    limit: int = Query(default=20, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TelemetryRead]:
    stmt = select(TelemetryRecord)
    if task_id:
        stmt = stmt.where(TelemetryRecord.task_id == task_id)
    stmt = stmt.order_by(TelemetryRecord.reported_at.desc()).limit(limit)
    records = db.execute(stmt).scalars().all()
    return [TelemetryRead.model_validate(item) for item in records]


@router.get("/telemetry/query", response_model=list[TelemetryRead])
def query_telemetry(
    task_id: int | None = None,
    device_id: int | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = Query(default=500, ge=1, le=2000),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TelemetryRead]:
    normalized_start = (
        start_time.astimezone(APP_TZ).replace(tzinfo=None)
        if start_time and start_time.tzinfo
        else start_time
    )
    normalized_end = (
        end_time.astimezone(APP_TZ).replace(tzinfo=None)
        if end_time and end_time.tzinfo
        else end_time
    )
    if normalized_start and normalized_end and normalized_start > normalized_end:
        raise HTTPException(status_code=400, detail="开始时间不能晚于结束时间。")

    stmt = select(TelemetryRecord)
    if task_id:
        stmt = stmt.where(TelemetryRecord.task_id == task_id)
    if device_id:
        stmt = stmt.where(TelemetryRecord.device_id == device_id)
    if normalized_start:
        stmt = stmt.where(TelemetryRecord.reported_at >= normalized_start)
    if normalized_end:
        stmt = stmt.where(TelemetryRecord.reported_at <= normalized_end)
    stmt = stmt.order_by(TelemetryRecord.reported_at.desc()).limit(limit)
    records = db.execute(stmt).scalars().all()
    return [TelemetryRead.model_validate(item) for item in records]


@router.get("/telemetry/history", response_model=list[TelemetryRead])
def telemetry_history(
    task_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TelemetryRead]:
    records = db.execute(
        select(TelemetryRecord)
        .where(TelemetryRecord.task_id == task_id)
        .order_by(TelemetryRecord.reported_at.asc())
    ).scalars().all()
    return [TelemetryRead.model_validate(item) for item in records]


@router.get("/alerts", response_model=list[AlertRead])
def list_alerts(
    task_id: int | None = None,
    status: str | None = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertRead]:
    stmt = select(AlertRecord).order_by(AlertRecord.triggered_at.desc())
    if task_id:
        stmt = stmt.where(AlertRecord.task_id == task_id)
    if status:
        stmt = stmt.where(AlertRecord.status == status)
    alerts = db.execute(stmt).scalars().all()
    return [AlertRead.model_validate(alert) for alert in alerts]


@router.patch("/alerts/{alert_id}", response_model=AlertRead)
def update_alert(
    alert_id: int,
    payload: AlertUpdate,
    current_user: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> AlertRead:
    alert = db.get(AlertRecord, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="告警不存在。")
    alert.status = payload.status
    alert.acknowledged_by_id = current_user.id
    alert.resolution_notes = payload.resolution_notes
    if payload.status == "RESOLVED":
        alert.resolved_at = utc_now()
    db.commit()
    db.refresh(alert)
    log_operation(
        db,
        current_user,
        "HANDLE_ALERT",
        "ALERT",
        str(alert.id),
        f"更新告警状态为 {payload.status}",
    )
    return AlertRead.model_validate(alert)


@router.get("/logs", response_model=list[OperationLogRead])
def list_logs(
    _: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> list[OperationLogRead]:
    logs = db.execute(select(OperationLog).order_by(OperationLog.created_at.desc()).limit(200)).scalars().all()
    return [OperationLogRead.model_validate(log_item) for log_item in logs]


@router.get("/settings", response_model=list[SystemSettingRead])
def list_settings(
    _: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> list[SystemSettingRead]:
    settings = db.execute(select(SystemSetting).order_by(SystemSetting.key.asc())).scalars().all()
    return [SystemSettingRead.model_validate(item) for item in settings]


@router.put("/settings/{setting_key}", response_model=SystemSettingRead)
def update_setting(
    setting_key: str,
    payload: SystemSettingUpdate,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> SystemSettingRead:
    setting = db.get(SystemSetting, setting_key)
    if not setting:
        raise HTTPException(status_code=404, detail="配置项不存在。")
    setting.value = payload.value
    db.commit()
    db.refresh(setting)
    log_operation(
        db,
        current_user,
        "UPDATE_SETTING",
        "SETTING",
        setting.key,
        f"更新系统参数 {setting.key}",
    )
    return SystemSettingRead.model_validate(setting)


@router.get("/reports/task-summary")
def task_summary(
    task_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在。")
    telemetry = db.execute(
        select(TelemetryRecord)
        .where(TelemetryRecord.task_id == task_id)
        .order_by(TelemetryRecord.reported_at.asc())
    ).scalars().all()
    alerts = db.execute(
        select(AlertRecord)
        .where(AlertRecord.task_id == task_id)
        .order_by(AlertRecord.triggered_at.desc())
    ).scalars().all()
    if telemetry:
        latest = telemetry[-1]
        max_altitude = max(item.altitude for item in telemetry)
        min_temperature = min(item.temperature for item in telemetry)
        max_speed = max(item.speed for item in telemetry)
    else:
        latest = None
        max_altitude = 0
        min_temperature = 0
        max_speed = 0
    return {
        "task": TaskRead.model_validate(task).model_dump(mode="json"),
        "metrics": {
            "telemetry_count": len(telemetry),
            "alert_count": len(alerts),
            "unresolved_alert_count": len([item for item in alerts if item.status != "RESOLVED"]),
            "max_altitude": max_altitude,
            "min_temperature": min_temperature,
            "max_speed": max_speed,
            "last_position": {
                "longitude": latest.longitude,
                "latitude": latest.latitude,
                "reported_at": latest.reported_at.isoformat(),
            }
            if latest
            else None,
        },
    }


@router.get("/reports/export/telemetry.csv", response_class=PlainTextResponse)
def export_telemetry_csv(
    task_id: int,
    _: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> str:
    telemetry = db.execute(
        select(TelemetryRecord)
        .where(TelemetryRecord.task_id == task_id)
        .order_by(TelemetryRecord.reported_at.asc())
    ).scalars().all()
    return export_rows_to_csv(
        [
            "id",
            "task_id",
            "device_id",
            "reported_at",
            "longitude",
            "latitude",
            "altitude",
            "speed",
            "direction",
            "temperature",
            "humidity",
            "pressure",
            "battery_level",
            "signal_strength",
        ],
        [
            [
                item.id,
                item.task_id,
                item.device_id,
                item.reported_at.isoformat(),
                item.longitude,
                item.latitude,
                item.altitude,
                item.speed,
                item.direction,
                item.temperature,
                item.humidity,
                item.pressure,
                item.battery_level,
                item.signal_strength,
            ]
            for item in telemetry
        ],
    )


@router.get("/reports/export/alerts.csv", response_class=PlainTextResponse)
def export_alerts_csv(
    task_id: int,
    _: User = Depends(require_roles("ADMIN", "OPERATOR")),
    db: Session = Depends(get_db),
) -> str:
    alerts = db.execute(
        select(AlertRecord)
        .where(AlertRecord.task_id == task_id)
        .order_by(AlertRecord.triggered_at.asc())
    ).scalars().all()
    return export_rows_to_csv(
        ["id", "alert_type", "level", "status", "message", "triggered_at", "resolved_at"],
        [
            [
                item.id,
                item.alert_type,
                item.level,
                item.status,
                item.message,
                item.triggered_at.isoformat(),
                item.resolved_at.isoformat() if item.resolved_at else "",
            ]
            for item in alerts
        ],
    )
