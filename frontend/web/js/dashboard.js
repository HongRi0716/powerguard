/**
 * Dashboard 页面逻辑
 */

// 页面加载时初始化
document.addEventListener("DOMContentLoaded", async () => {
  await init();
});

async function init() {
  // 检查后端状态
  checkBackendStatus();

  // 加载统计数据
  await loadStatistics();

  // 加载最近事件
  await loadRecentEvents();

  // 定时刷新
  setInterval(loadStatistics, 30000); // 每30秒刷新统计
  setInterval(loadRecentEvents, 15000); // 每15秒刷新事件
}

/**
 * 检查后端状态
 */
async function checkBackendStatus() {
  try {
    const response = await api.healthCheck();
    updateStatus(true, response.version);
  } catch (error) {
    updateStatus(false);
  }
}

function updateStatus(online, version = "") {
  const statusDot = document.getElementById("statusDot");
  const statusText = document.getElementById("statusText");

  if (online) {
    statusDot.className = "status-dot online";
    statusText.textContent = `在线 ${version}`;
  } else {
    statusDot.className = "status-dot offline";
    statusText.textContent = "离线";
  }
}

/**
 * 加载统计数据
 */
async function loadStatistics() {
  try {
    // 加载人脸数量
    const facesResponse = await api.listFaces();
    document.getElementById("totalPersons").textContent =
      facesResponse.count || 0;

    // 加载区域数量
    const zonesResponse = await api.listZones();
    document.getElementById("totalZones").textContent =
      zonesResponse.count || 0;

    // 加载今日事件数量
    const today = new Date().toISOString().split("T")[0];
    const eventsResponse = await api.listEvents({
      startTime: today + "T00:00:00",
      limit: 1000,
    });
    document.getElementById("totalEvents").textContent =
      eventsResponse.count || 0;

    // 活动摄像头（暂时固定为0）
    document.getElementById("activeCameras").textContent = 0;
  } catch (error) {
    console.error("加载统计数据失败:", error);
  }
}

/**
 * 加载最近事件
 */
async function loadRecentEvents() {
  try {
    const response = await api.listEvents({ limit: 10 });
    displayEvents(response.events || []);
  } catch (error) {
    console.error("加载事件失败:", error);
    showEmptyState();
  }
}

function displayEvents(events) {
  const eventsList = document.getElementById("eventsList");

  if (events.length === 0) {
    showEmptyState();
    return;
  }

  eventsList.innerHTML = events
    .map(
      (event) => `
        <div class="event-item">
            <div class="event-info">
                <div class="event-title">${escapeHtml(
                  event.message || event.event_type
                )}</div>
                <div class="event-meta">
                    ${formatTimestamp(event.timestamp)} 
                    ${event.track_id ? `· 跟踪ID: ${event.track_id}` : ""}
                </div>
            </div>
            <div class="event-badge ${getEventClass(event.classified)}">
                ${getEventLabel(event.classified)}
            </div>
        </div>
    `
    )
    .join("");
}

function showEmptyState() {
  const eventsList = document.getElementById("eventsList");
  eventsList.innerHTML = `
        <div class="empty-state">
            <p>暂无事件记录</p>
        </div>
    `;
}

function getEventClass(classified) {
  const classMap = {
    CRITICAL: "critical",
    WARN: "warning",
    INFO: "info",
  };
  return classMap[classified] || "info";
}

function getEventLabel(classified) {
  const labelMap = {
    CRITICAL: "严重",
    WARN: "警告",
    INFO: "信息",
  };
  return labelMap[classified] || "未知";
}

function formatTimestamp(timestamp) {
  if (!timestamp) return "";

  try {
    const date = new Date(timestamp);
    const now = new Date();
    const diff = now - date;

    // 少于1分钟
    if (diff < 60000) {
      return "刚刚";
    }
    // 少于1小时
    if (diff < 3600000) {
      return `${Math.floor(diff / 60000)}分钟前`;
    }
    // 少于1天
    if (diff < 86400000) {
      return `${Math.floor(diff / 3600000)}小时前`;
    }
    // 超过1天，显示具体时间
    return date.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch (error) {
    return timestamp;
  }
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

/**
 * 刷新事件列表
 */
async function refreshEvents() {
  await loadRecentEvents();
}
