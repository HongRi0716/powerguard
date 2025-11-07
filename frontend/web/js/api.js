/**
 * PowerGuard V2 API客户端
 */

const API_BASE = window.location.origin;
const API_V1 = `${API_BASE}/api/v1`;

class PowerGuardAPI {
  constructor() {
    this.baseURL = API_V1;
    this.wsURL = `ws://${window.location.host}/ws/video`;
  }

  /**
   * 通用请求方法
   */
  async request(endpoint, options = {}) {
    const url = `${this.baseURL}${endpoint}`;

    try {
      const response = await fetch(url, {
        ...options,
        headers: {
          ...options.headers,
        },
      });

      if (!response.ok) {
        throw new Error(`HTTP错误: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error("API请求失败:", error);
      throw error;
    }
  }

  /**
   * 视频相关 API
   */
  async uploadVideo(file) {
    const formData = new FormData();
    formData.append("file", file);

    return this.request("/video/upload", {
      method: "POST",
      body: formData,
    });
  }

  async detectObjects(file, textPrompt = "person", threshold = 0.3) {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("text_prompt", textPrompt);
    formData.append("threshold", threshold);

    return this.request("/video/detect", {
      method: "POST",
      body: formData,
    });
  }

  async processFrame(file, config = {}) {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("text_prompt", config.textPrompt || "person");
    formData.append("threshold", config.threshold || 0.3);
    formData.append("enable_face", config.enableFace !== false);
    formData.append("enable_zone", config.enableZone !== false);
    formData.append("enable_event", config.enableEvent !== false);

    return this.request("/video/process_frame", {
      method: "POST",
      body: formData,
    });
  }

  async getTrackerConfig() {
    return this.request("/video/tracker/config");
  }

  async getTrackerStatus() {
    return this.request("/video/tracker/status");
  }

  async resetTracker() {
    return this.request("/video/reset_tracker", {
      method: "POST",
    });
  }

  /**
   * 人脸管理 API
   */
  async listFaces() {
    return this.request("/face/list");
  }

  async registerFace(personName, files, metadata = {}) {
    const formData = new FormData();
    formData.append("person_name", personName);

    files.forEach((file) => {
      formData.append("files", file);
    });

    if (metadata.role) {
      formData.append("role", metadata.role);
    }
    if (metadata.authorizedZones) {
      formData.append(
        "authorized_zones",
        JSON.stringify(metadata.authorizedZones)
      );
    }
    if (metadata.notes) {
      formData.append("notes", metadata.notes);
    }

    return this.request("/face/register", {
      method: "POST",
      body: formData,
    });
  }

  async getFaceDetails(personName) {
    return this.request(`/face/${encodeURIComponent(personName)}/details`);
  }

  async getFaceImage(personName, imageName) {
    return `${this.baseURL}/face/${encodeURIComponent(
      personName
    )}/image/${encodeURIComponent(imageName)}`;
  }

  async updateFace(personName, metadata) {
    const formData = new FormData();

    if (metadata.role) {
      formData.append("role", metadata.role);
    }
    if (metadata.authorizedZones) {
      formData.append(
        "authorized_zones",
        JSON.stringify(metadata.authorizedZones)
      );
    }
    if (metadata.notes) {
      formData.append("notes", metadata.notes);
    }

    return this.request(`/face/${encodeURIComponent(personName)}`, {
      method: "PUT",
      body: formData,
    });
  }

  async deleteFace(personName) {
    return this.request(`/face/${encodeURIComponent(personName)}`, {
      method: "DELETE",
    });
  }

  async recognizeFace(file) {
    const formData = new FormData();
    formData.append("file", file);

    return this.request("/face/recognize", {
      method: "POST",
      body: formData,
    });
  }

  /**
   * 区域管理 API
   */
  async listZones() {
    return this.request("/zones/list");
  }

  async createZone(zoneData) {
    return this.request("/zones/create", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(zoneData),
    });
  }

  async getZone(zoneName) {
    return this.request(`/zones/${encodeURIComponent(zoneName)}`);
  }

  async updateZone(zoneName, zoneData) {
    return this.request(`/zones/${encodeURIComponent(zoneName)}`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(zoneData),
    });
  }

  async deleteZone(zoneName) {
    return this.request(`/zones/${encodeURIComponent(zoneName)}`, {
      method: "DELETE",
    });
  }

  async saveZones(configPath = null) {
    return this.request("/zones/save", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ config_path: configPath }),
    });
  }

  /**
   * 事件管理 API
   */
  async listEvents(params = {}) {
    const queryParams = new URLSearchParams();

    if (params.startTime) queryParams.append("start_time", params.startTime);
    if (params.endTime) queryParams.append("end_time", params.endTime);
    if (params.eventType) queryParams.append("event_type", params.eventType);
    if (params.limit) queryParams.append("limit", params.limit);

    const queryString = queryParams.toString();
    const endpoint = `/events/list${queryString ? "?" + queryString : ""}`;

    return this.request(endpoint);
  }

  async getEventDetail(eventId) {
    return this.request(`/events/${encodeURIComponent(eventId)}`);
  }

  async getEventStatistics(startTime = null, endTime = null) {
    const queryParams = new URLSearchParams();

    if (startTime) queryParams.append("start_time", startTime);
    if (endTime) queryParams.append("end_time", endTime);

    const queryString = queryParams.toString();
    const endpoint = `/events/statistics${
      queryString ? "?" + queryString : ""
    }`;

    return this.request(endpoint);
  }

  getEventExportUrl(params = {}) {
    const queryParams = new URLSearchParams();

    if (params.startTime) queryParams.append("start_time", params.startTime);
    if (params.endTime) queryParams.append("end_time", params.endTime);
    if (params.eventType) queryParams.append("event_type", params.eventType);

    const queryString = queryParams.toString();
    return `${this.baseURL}/events/export/csv${
      queryString ? "?" + queryString : ""
    }`;
  }

  /**
   * 规则管理 API
   */
  async listRules() {
    return this.request("/rules/list");
  }

  async getRule(ruleId) {
    return this.request(`/rules/${encodeURIComponent(ruleId)}`);
  }

  async createRule(ruleData) {
    return this.request("/rules/create", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(ruleData),
    });
  }

  async updateRule(ruleId, ruleData) {
    return this.request(`/rules/${encodeURIComponent(ruleId)}`, {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(ruleData),
    });
  }

  async deleteRule(ruleId) {
    return this.request(`/rules/${encodeURIComponent(ruleId)}`, {
      method: "DELETE",
    });
  }

  async toggleRule(ruleId) {
    return this.request(`/rules/${encodeURIComponent(ruleId)}/toggle`, {
      method: "POST",
    });
  }

  /**
   * 健康检查
   */
  async healthCheck() {
    const response = await fetch(`${API_BASE}/health`);
    return response.json();
  }

  /**
   * WebSocket 连接
   */
  connectWebSocket(callbacks = {}) {
    const ws = new WebSocket(this.wsURL);

    ws.onopen = () => {
      console.log("WebSocket 连接已建立");
      if (callbacks.onOpen) callbacks.onOpen();
    };

    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      if (callbacks.onMessage) callbacks.onMessage(data);
    };

    ws.onerror = (error) => {
      console.error("WebSocket 错误:", error);
      if (callbacks.onError) callbacks.onError(error);
    };

    ws.onclose = () => {
      console.log("WebSocket 连接已关闭");
      if (callbacks.onClose) callbacks.onClose();
    };

    return ws;
  }
}

// 导出API实例
const api = new PowerGuardAPI();

// 兼容性：同时挂载到window对象
if (typeof window !== "undefined") {
  window.api = api;
}
