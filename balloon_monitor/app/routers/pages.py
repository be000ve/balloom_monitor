from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.config import APP_NAME, APP_VERSION, TEMPLATES_DIR


router = APIRouter()
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def render_page(request: Request, template_name: str, page_key: str, title: str) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        template_name,
        {
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "page_key": page_key,
            "page_title": title,
        },
    )


@router.get("/", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    return render_page(request, "login.html", "login", "系统登录")


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request) -> HTMLResponse:
    return render_page(request, "dashboard.html", "dashboard", "实时监测大屏")


@router.get("/tasks", response_class=HTMLResponse)
async def tasks_page(request: Request) -> HTMLResponse:
    return render_page(request, "tasks.html", "tasks", "任务管理")


@router.get("/devices", response_class=HTMLResponse)
async def devices_page(request: Request) -> HTMLResponse:
    return render_page(request, "devices.html", "devices", "设备管理")


@router.get("/telemetry", response_class=HTMLResponse)
async def telemetry_page(request: Request) -> HTMLResponse:
    return render_page(request, "telemetry.html", "telemetry", "数据查询")


@router.get("/alerts", response_class=HTMLResponse)
async def alerts_page(request: Request) -> HTMLResponse:
    return render_page(request, "alerts.html", "alerts", "告警中心")


@router.get("/reports", response_class=HTMLResponse)
async def reports_page(request: Request) -> HTMLResponse:
    return render_page(request, "reports.html", "reports", "报表与导出")


@router.get("/logs", response_class=HTMLResponse)
async def logs_page(request: Request) -> HTMLResponse:
    return render_page(request, "logs.html", "logs", "系统日志")


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request) -> HTMLResponse:
    return render_page(request, "settings.html", "settings", "系统设置")


@router.get("/users", response_class=HTMLResponse)
async def users_page(request: Request) -> HTMLResponse:
    return render_page(request, "users.html", "users", "用户管理")
