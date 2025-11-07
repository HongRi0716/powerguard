const NAV_ITEMS = [
  {
    key: "dashboard",
    label: "控制台",
    icon: "📊",
    path: "/web/index.html",
  },
  {
    key: "video",
    label: "视频处理",
    icon: "📹",
    path: "/web/pages/tracking_interface.html",
  },
  {
    key: "face",
    label: "人员管理",
    icon: "👤",
    path: "/web/pages/face_management.html",
  },
  {
    key: "zone",
    label: "区域管理",
    icon: "🗺️",
    path: "/web/pages/zone_management.html",
  },
  {
    key: "rule",
    label: "规则管理",
    icon: "⚙️",
    path: "/web/pages/rule_management.html",
  },
  {
    key: "event",
    label: "事件日志",
    icon: "📋",
    path: "/web/pages/event_log.html",
  },
];

function getCurrentPageKey() {
  const path = window.location.pathname.replace(/\\/g, "/");

  // 处理 tracking_interface.html
  if (
    path.endsWith("/tracking_interface.html") ||
    path.endsWith("/web/pages/tracking_interface.html") ||
    path === "/tracking_interface.html"
  ) {
    return "video";
  }

  // 处理 /web/ 路径
  const mapping = {
    "/web/index.html": "dashboard",
    "/index.html": "dashboard", // 根路径也映射到dashboard
    "/web/pages/face_management.html": "face",
    "/pages/face_management.html": "face",
    "/web/pages/zone_management.html": "zone",
    "/pages/zone_management.html": "zone",
    "/web/pages/event_log.html": "event",
    "/pages/event_log.html": "event",
    "/web/pages/rule_management.html": "rule",
    "/pages/rule_management.html": "rule",
    "/web/pages/tracking_interface.html": "video",
    "/pages/tracking_interface.html": "video",
  };

  if (mapping[path]) {
    return mapping[path];
  }

  // 如果路径不完全匹配，尝试模糊匹配
  const found = Object.entries(mapping).find(([keyPath]) =>
    path.endsWith(keyPath)
  );
  if (found) {
    return found[1];
  }

  return null;
}

export function renderNavbar(containerId = "appNavbar") {
  const container = document.getElementById(containerId);
  if (!container) {
    console.warn(`Navbar container #${containerId} 未找到`);
    return;
  }

  const currentKey = getCurrentPageKey();

  const nav = document.createElement("nav");
  nav.className = "top-nav";
  nav.innerHTML = `
    <div class="nav-brand">
      <h1>⚡ PowerGuard V2</h1>
      <span class="version">智能视频监控系统</span>
    </div>
    <div class="nav-menu">
      ${NAV_ITEMS.map((item) => {
        const isActive = item.key === currentKey;
        return `
          <a href="${item.path}" class="nav-item${
          isActive ? " active" : ""
        }" data-key="${item.key}">
            <span class="icon">${item.icon}</span>
            <span>${item.label}</span>
          </a>
        `;
      }).join("")}
    </div>
    <div class="nav-status">
      <div class="status-indicator">
        <span class="status-dot" id="statusDot"></span>
        <span id="statusText">系统正常</span>
      </div>
      <button class="btn-icon" type="button" id="themeToggleBtn" title="切换主题">
        🌓
      </button>
    </div>
  `;

  container.innerHTML = "";
  container.appendChild(nav);

  initNavbarTheme();
}

function initNavbarTheme() {
  const html = document.documentElement;
  const savedTheme = localStorage.getItem("theme") || "light";
  html.setAttribute("data-theme", savedTheme);

  const statusDot = document.getElementById("statusDot");
  if (statusDot) {
    statusDot.classList.add("active");
  }

  const toggleBtn = document.getElementById("themeToggleBtn");
  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      const currentTheme = html.getAttribute("data-theme") || "light";
      const newTheme = currentTheme === "dark" ? "light" : "dark";
      html.setAttribute("data-theme", newTheme);
      localStorage.setItem("theme", newTheme);
    });
  }
}

// 样式注入，确保仅添加一次
const NAVBAR_STYLE_ID = "powerguard-navbar-style";
function injectNavbarStyles() {
  if (document.getElementById(NAVBAR_STYLE_ID)) return;

  const style = document.createElement("style");
  style.id = NAVBAR_STYLE_ID;
  style.textContent = `
    .top-nav {
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      color: white;
      padding: 0 30px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
      position: sticky;
      top: 0;
      z-index: 1000;
      height: 70px;
    }

    .nav-brand h1 {
      font-size: 24px;
      margin: 0;
      font-weight: 700;
    }

    .nav-brand .version {
      font-size: 12px;
      opacity: 0.9;
      display: block;
      margin-top: 2px;
    }

    .nav-menu {
      display: flex;
      gap: 5px;
      flex: 1;
      justify-content: center;
    }

    .nav-item {
      display: flex;
      align-items: center;
      gap: 8px;
      padding: 10px 15px;
      border-radius: 8px;
      text-decoration: none;
      color: white;
      transition: all 0.3s;
      font-size: 14px;
      white-space: nowrap;
    }

    .nav-item:hover {
      background: rgba(255, 255, 255, 0.2);
      transform: translateY(-2px);
    }

    .nav-item.active {
      background: rgba(255, 255, 255, 0.25);
      font-weight: 600;
    }

    .nav-item .icon {
      font-size: 18px;
    }

    .nav-status {
      display: flex;
      align-items: center;
      gap: 15px;
    }

    .status-indicator {
      display: flex;
      align-items: center;
      gap: 8px;
      background: rgba(255, 255, 255, 0.15);
      padding: 8px 15px;
      border-radius: 20px;
      font-size: 13px;
    }

    .status-dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #ffc107;
      animation: pulse 2s infinite;
    }

    .status-dot.active {
      background: #4caf50;
    }

    @keyframes pulse {
      0%,
      100% {
        opacity: 1;
      }
      50% {
        opacity: 0.5;
      }
    }

    .btn-icon {
      background: rgba(255, 255, 255, 0.2);
      border: none;
      width: 40px;
      height: 40px;
      border-radius: 50%;
      font-size: 20px;
      cursor: pointer;
      transition: all 0.3s;
    }

    .btn-icon:hover {
      background: rgba(255, 255, 255, 0.3);
      transform: scale(1.1);
    }

    @media (max-width: 1200px) {
      .nav-item span:not(.icon) {
        display: none;
      }
    }

    @media (max-width: 768px) {
      .top-nav {
        padding: 0 15px;
      }
      .nav-brand h1 {
        font-size: 18px;
      }
      .nav-brand .version {
        display: none;
      }
    }
  `;
  document.head.appendChild(style);
}

injectNavbarStyles();

document.addEventListener("DOMContentLoaded", () => {
  if (!document.querySelector("#appNavbar")) {
    const wrapper = document.createElement("div");
    wrapper.id = "appNavbar";
    document.body.insertBefore(wrapper, document.body.firstChild);
  }
  renderNavbar("appNavbar");
});
