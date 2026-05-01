from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str
    password: str


class UserRead(ORMModel):
    id: int
    username: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(default="", max_length=100)
    password: str = Field(min_length=6, max_length=50)
    role: str = Field(default="VIEWER")
    is_active: bool = True


class UserUpdate(BaseModel):
    full_name: str = Field(default="", max_length=100)
    role: str = Field(default="VIEWER")
    is_active: bool = True


class PasswordResetRequest(BaseModel):
    password: str = Field(min_length=6, max_length=50)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


class TaskCreate(BaseModel):
    task_code: str = Field(min_length=2, max_length=50)
    task_name: str = Field(min_length=2, max_length=100)
    balloon_code: str = Field(default="")
    payload_code: str = Field(default="")
    operator_name: str = Field(default="")
    status: str = Field(default="PENDING")
    notes: str = Field(default="")


class TaskStatusUpdate(BaseModel):
    status: str


class TaskRead(ORMModel):
    id: int
    task_code: str
    task_name: str
    balloon_code: str
    payload_code: str
    operator_name: str
    status: str
    start_time: datetime | None
    end_time: datetime | None
    notes: str
    created_at: datetime
    updated_at: datetime


class DeviceCreate(BaseModel):
    device_code: str = Field(min_length=2, max_length=50)
    device_name: str = Field(min_length=2, max_length=100)
    device_model: str = Field(default="")
    communication_type: str = Field(default="HTTP")
    is_active: bool = True


class DeviceAssignmentUpdate(BaseModel):
    task_id: int | None = None


class DeviceRead(ORMModel):
    id: int
    device_code: str
    device_name: str
    device_model: str
    communication_type: str
    status: str
    is_active: bool
    current_task_id: int | None
    last_reported_at: datetime | None
    last_signal_strength: float | None
    created_at: datetime
    updated_at: datetime


class TelemetryIngestRequest(BaseModel):
    task_id: int
    device_id: int
    reported_at: datetime
    longitude: float
    latitude: float
    altitude: float = 0
    speed: float = 0
    direction: float = 0
    temperature: float = 0
    humidity: float = 0
    pressure: float = 0
    battery_level: float = 0
    signal_strength: float = 0
    raw_payload: str = ""


class TelemetryRead(ORMModel):
    id: int
    task_id: int
    device_id: int
    reported_at: datetime
    longitude: float
    latitude: float
    altitude: float
    speed: float
    direction: float
    temperature: float
    humidity: float
    pressure: float
    battery_level: float
    signal_strength: float
    raw_payload: str
    created_at: datetime


class AlertUpdate(BaseModel):
    status: str
    resolution_notes: str = ""


class AlertRead(ORMModel):
    id: int
    task_id: int | None
    device_id: int | None
    alert_type: str
    level: str
    message: str
    status: str
    triggered_at: datetime
    resolved_at: datetime | None
    acknowledged_by_id: int | None
    resolution_notes: str


class OperationLogRead(ORMModel):
    id: int
    user_id: int | None
    username: str
    action: str
    target_type: str
    target_id: str
    detail: str
    created_at: datetime


class SystemSettingUpdate(BaseModel):
    value: str


class SystemSettingRead(ORMModel):
    key: str
    value: str
    description: str
    updated_at: datetime
