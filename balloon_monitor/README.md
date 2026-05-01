# 探空气球实时监测软件 V1.0

这是一个按 PRD V1.0 落地的基础可运行版本，采用 `FastAPI + SQLite + 模板页面` 方案，实现了以下核心能力：

- 用户登录与角色权限
- 任务管理
- 设备管理与任务绑定
- 遥测数据接入
- 实时监测大屏
- 历史数据查询
- 历史轨迹回放
- 曲线分析
- 告警中心
- 报表导出
- 系统日志
- 系统参数设置
- 用户管理与密码重置

## 目录结构

```text
balloon_monitor/
├─ app/
│  ├─ main.py
│  ├─ models.py
│  ├─ routers/
│  ├─ templates/
│  └─ static/
├─ data/
├─ requirements.txt
└─ README.md
```

## 启动方式

在 `E:\Program\Python\software` 目录下执行：

```powershell
Set-Location E:\Program\Python\software\balloon_monitor
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

启动后访问：

```text
http://127.0.0.1:8000
```

首次启动会自动创建 SQLite 数据库并写入演示数据。

## 默认账号

- 管理员：`admin / Admin@123`
- 操作员：`operator / Operator@123`
- 只读用户：`viewer / Viewer@123`

## 遥测接入接口

接口地址：

```text
POST /api/telemetry/ingest
```

示例 JSON：

```json
{
  "task_id": 1,
  "device_id": 1,
  "reported_at": "2026-03-27T14:50:00+08:00",
  "longitude": 121.52,
  "latitude": 31.28,
  "altitude": 3200,
  "speed": 18.5,
  "direction": 95,
  "temperature": -12,
  "humidity": 46,
  "pressure": 760,
  "battery_level": 58,
  "signal_strength": 73,
  "raw_payload": "demo-packet"
}
```

## 模拟实时上报

如果你想快速看到大屏实时刷新效果，可以先启动系统，再执行：

```powershell
Set-Location E:\Program\Python\software\balloon_monitor
..\.venv\Scripts\python scripts\simulate_telemetry.py
```

## 当前版本说明

这个版本重点是把 V1.0 的主链路跑通，方便你继续做以下事情：

1. 接入真实设备协议
2. 替换地图底图或接入国产地图服务
3. 增加更细的报表模板
4. 增加用户手册截图
5. 为软著准备代码页和文档页
