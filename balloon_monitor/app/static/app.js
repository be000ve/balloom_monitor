const TOKEN_KEY = "bm_token";
const USER_KEY = "bm_user";

function setAuthState(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

function clearAuthState() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

function getToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

function getCurrentUser() {
  const raw = localStorage.getItem(USER_KEY);
  return raw ? JSON.parse(raw) : null;
}

function ensureAuth() {
  if (!getToken()) {
    window.location.href = "/";
  }
}

function fillCurrentUser() {
  const node = document.getElementById("current-user");
  const user = getCurrentUser();
  if (node) {
    node.innerHTML = user
      ? `<div class="user-card-copy"><strong>${user.full_name || user.username}</strong><span>${user.role}</span></div>`
      : "<span>未登录</span>";
  }
  syncRoleNavigation(user);
}

function syncRoleNavigation(user) {
  const role = user?.role || "";
  document.querySelectorAll("[data-roles]").forEach((element) => {
    const allowedRoles = (element.dataset.roles || "").split(",").map((item) => item.trim()).filter(Boolean);
    const allowed = !allowedRoles.length || allowedRoles.includes(role);
    element.hidden = !allowed;
  });
}

function requirePageRoles(...roles) {
  const user = getCurrentUser();
  if (!user) {
    logout();
    return false;
  }
  if (roles.length && !roles.includes(user.role)) {
    window.alert("当前账号没有访问此页面的权限。");
    window.location.href = "/dashboard";
    return false;
  }
  return true;
}

function logout() {
  clearAuthState();
  window.location.href = "/";
}

async function apiFetch(url, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const response = await fetch(url, {...options, headers});
  if (response.status === 401) {
    logout();
    throw new Error("登录已失效，请重新登录。");
  }
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = typeof data === "string" ? data : data.detail;
    throw new Error(detail || "请求失败");
  }
  return data;
}

function formatDateTime(value) {
  if (!value) return "-";
  return new Date(value).toLocaleString("zh-CN", {hour12: false});
}

function formatTime(value) {
  if (!value) return "-";
  return new Date(value).toLocaleTimeString("zh-CN", {hour12: false});
}

async function downloadWithAuth(url, fileName) {
  const token = getToken();
  const response = await fetch(url, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!response.ok) {
    if (response.status === 401) {
      logout();
    }
    const text = await response.text();
    throw new Error(text || "下载失败");
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
}

function downloadTextFile(text, fileName, mimeType = "text/plain;charset=utf-8") {
  const blob = new Blob([text], {type: mimeType});
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = fileName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
}

function rowsToCsv(headers, rows) {
  const escapeCell = (value) => {
    const text = value === null || value === undefined ? "" : String(value);
    const escaped = text.replaceAll("\"", "\"\"");
    return /[,"\n]/.test(escaped) ? `"${escaped}"` : escaped;
  };
  const lines = [headers.map(escapeCell).join(",")];
  rows.forEach((row) => {
    lines.push(row.map(escapeCell).join(","));
  });
  return lines.join("\n");
}
