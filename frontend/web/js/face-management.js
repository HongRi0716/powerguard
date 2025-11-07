import "./navbar.js";

const state = {
  faces: [],
  filteredFaces: [],
  activeRole: "all",
  uploadedFiles: [],
};

const faceModal = document.getElementById("faceModal");
const detailModal = document.getElementById("faceDetailModal");
const recognizeModal = document.getElementById("recognizeModal");

const faceForm = document.getElementById("faceForm");
const faceFormMode = document.getElementById("faceFormMode");
const inputPersonName = document.getElementById("inputPersonName");
const inputPersonRole = document.getElementById("inputPersonRole");
const inputAuthorizedZones = document.getElementById("inputAuthorizedZones");
const inputPersonNotes = document.getElementById("inputPersonNotes");
const inputFaceFiles = document.getElementById("inputFaceFiles");
const faceImagePreview = document.getElementById("faceImagePreview");

const facesGrid = document.getElementById("facesGrid");
const emptyState = document.getElementById("emptyState");
const facesLoading = document.getElementById("facesLoading");

const statTotalFaces = document.getElementById("statTotalFaces");
const statAuthorizedFaces = document.getElementById("statAuthorizedFaces");
const statLastUpdated = document.getElementById("statLastUpdated");

const roleFilters = document.getElementById("roleFilters");
const searchInput = document.getElementById("searchInput");

const faceDetailBody = document.getElementById("faceDetailBody");
const recognizeFileInput = document.getElementById("recognizeFileInput");
const recognizeResult = document.getElementById("recognizeResult");

function openModal(modal) {
  modal.classList.add("active");
}

function closeModal(modal) {
  modal.classList.remove("active");
  if (modal === recognizeModal) {
    recognizeFileInput.value = "";
    recognizeResult.style.display = "none";
    recognizeResult.innerHTML = "";
  }
}

document.querySelectorAll("[data-close-modal]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const modal = btn.closest(".modal");
    if (modal) closeModal(modal);
  });
});

window.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    [faceModal, detailModal, recognizeModal].forEach((modal) =>
      closeModal(modal)
    );
  }
});

function showLoading(show = true) {
  facesLoading.style.display = show ? "flex" : "none";
}

function resetFaceForm() {
  faceForm.reset();
  state.uploadedFiles = [];
  faceFormMode.value = "create";
  inputPersonName.removeAttribute("readonly");
  faceImagePreview.innerHTML = "";
}

inputFaceFiles?.addEventListener("change", (event) => {
  const files = Array.from(event.target.files || []);
  if (!files.length) return;

  state.uploadedFiles = files;
  faceImagePreview.innerHTML = files
    .map((file) => URL.createObjectURL(file))
    .map(
      (src) =>
        `<img src="${src}" alt="face" onload="URL.revokeObjectURL('${src}')" />`
    )
    .join("");
});

async function loadFaces() {
  showLoading(true);
  try {
    const response = await window.api.listFaces();
    const faces = response.faces || [];
    state.faces = Array.isArray(faces) ? faces : [];
    applyFilters();
    updateStats(response);
    buildRoleFilters();
  } catch (error) {
    console.error(error);
    alert("获取人员列表失败，请检查后端服务。");
  } finally {
    showLoading(false);
  }
}

function parseRole(face) {
  return face.role || face.metadata?.role || "未分类";
}

function parseZones(face) {
  const zones =
    face.authorized_zones ||
    face.metadata?.authorized_zones ||
    face.authorizedZones;

  if (!zones) return [];
  if (Array.isArray(zones)) return zones;
  if (typeof zones === "string") {
    try {
      const parsed = JSON.parse(zones);
      if (Array.isArray(parsed)) return parsed;
    } catch (_) {
      return zones
        .split(/[;,，、]/)
        .map((z) => z.trim())
        .filter(Boolean);
    }
  }
  return [];
}

function updateStats(response) {
  const total = state.faces.length;
  const authorized = state.faces.filter(
    (face) => parseZones(face).length
  ).length;
  const lastUpdated =
    response?.faces?.[0]?.updated_at || response?.faces?.[0]?.created_at;

  statTotalFaces.textContent = total;
  statAuthorizedFaces.textContent = authorized;
  statLastUpdated.textContent = lastUpdated
    ? new Date(lastUpdated).toLocaleString()
    : total
    ? "已同步"
    : "-";
}

function buildRoleFilters() {
  const roles = new Set();
  state.faces.forEach((face) => {
    const role = parseRole(face);
    if (role && role !== "未分类") roles.add(role);
  });

  const roleList = Array.from(roles).sort();

  roleFilters.innerHTML = [
    `<span class="filter-tag${
      state.activeRole === "all" ? " active" : ""
    }" data-role="all">全部</span>`,
    ...roleList.map(
      (role) =>
        `<span class="filter-tag${
          state.activeRole === role ? " active" : ""
        }" data-role="${role}">${role}</span>`
    ),
  ].join("");

  roleFilters.querySelectorAll(".filter-tag").forEach((tag) => {
    tag.addEventListener("click", () => {
      state.activeRole = tag.dataset.role;
      applyFilters();
      buildRoleFilters();
    });
  });
}

function applyFilters() {
  const keyword = (searchInput.value || "").trim().toLowerCase();

  state.filteredFaces = state.faces.filter((face) => {
    const role = parseRole(face);
    const matchesRole = state.activeRole === "all" || role === state.activeRole;

    const haystack = [
      face.person_name,
      role,
      face.notes || face.metadata?.notes,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();

    const matchesKeyword = keyword ? haystack.includes(keyword) : true;

    return matchesRole && matchesKeyword;
  });

  renderFaceCards();
}

function renderFaceCards() {
  if (!state.filteredFaces.length) {
    facesGrid.innerHTML = "";
    emptyState.style.display = "block";
    return;
  }

  emptyState.style.display = "none";

  facesGrid.innerHTML = state.filteredFaces
    .map((face) => {
      const role = parseRole(face);
      const zones = parseZones(face);
      const initials = face.person_name ? face.person_name[0] : "?";
      const notes = face.notes || face.metadata?.notes || "暂无备注";

      return `
        <article class="face-card" data-person="${face.person_name}">
          <div class="face-header">
            <div class="face-avatar">${initials}</div>
            <div class="face-info">
              <h3>${face.person_name}</h3>
              <div class="meta">${notes}</div>
              <div style="margin-top: 6px; display: flex; gap: 6px; flex-wrap: wrap;">
                <span class="badge badge--role">角色：${role}</span>
                <span class="badge badge--zones">授权：${
                  zones.length || 0
                } 个区域</span>
                <span class="badge">录入：${
                  face.created_at
                    ? new Date(face.created_at).toLocaleDateString()
                    : "未知"
                }</span>
              </div>
            </div>
          </div>
          <div class="face-actions">
            <button class="btn btn-secondary" type="button" data-action="detail" data-person="${
              face.person_name
            }">详情</button>
            <button class="btn btn-secondary" type="button" data-action="edit" data-person="${
              face.person_name
            }">编辑</button>
            <button class="btn btn-danger" type="button" data-action="delete" data-person="${
              face.person_name
            }">删除</button>
          </div>
        </article>
      `;
    })
    .join("");

  facesGrid.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", handleCardAction);
  });
}

function handleCardAction(event) {
  const action = event.currentTarget.dataset.action;
  const personName = event.currentTarget.dataset.person;
  const face = state.faces.find((item) => item.person_name === personName);
  if (!face) return;

  switch (action) {
    case "detail":
      openFaceDetail(personName);
      break;
    case "edit":
      openFaceModal("edit", face);
      break;
    case "delete":
      confirmDeleteFace(personName);
      break;
    default:
      break;
  }
}

function openFaceModal(mode = "create", face = null) {
  resetFaceForm();
  faceFormMode.value = mode;

  const title = document.getElementById("faceModalTitle");
  if (mode === "edit" && face) {
    title.textContent = "编辑人员信息";
    inputPersonName.value = face.person_name;
    inputPersonName.setAttribute("readonly", "true");
    inputPersonRole.value = parseRole(face) === "未分类" ? "" : parseRole(face);
    inputAuthorizedZones.value = parseZones(face).join(", ");
    inputPersonNotes.value = face.notes || face.metadata?.notes || "";
  } else {
    title.textContent = "注册人员";
  }

  openModal(faceModal);
}

async function saveFace() {
  const mode = faceFormMode.value;
  const personName = inputPersonName.value.trim();
  if (!personName) {
    alert("请填写人员姓名");
    return;
  }

  const role = inputPersonRole.value.trim();
  const notes = inputPersonNotes.value.trim();
  const zones = inputAuthorizedZones.value
    .split(/[;,，、]/)
    .map((z) => z.trim())
    .filter(Boolean);

  try {
    if (mode === "create") {
      if (!state.uploadedFiles.length) {
        alert("请至少上传一张人脸图像");
        return;
      }

      await window.api.registerFace(personName, state.uploadedFiles, {
        role,
        authorizedZones: zones,
        notes,
      });
      alert("人员注册成功");
    } else {
      await window.api.updateFace(personName, {
        role,
        authorized_zones: zones,
        notes,
      });
      alert("人员信息已更新");
    }

    closeModal(faceModal);
    await loadFaces();
  } catch (error) {
    console.error(error);
    alert(mode === "create" ? "注册人员失败，请检查数据" : "更新人员信息失败");
  }
}

async function confirmDeleteFace(personName) {
  if (!confirm(`确定要删除 ${personName} 吗？`)) return;

  try {
    await window.api.deleteFace(personName);
    alert("人员已删除");
    await loadFaces();
  } catch (error) {
    console.error(error);
    alert("删除失败，请稍后再试");
  }
}

async function openFaceDetail(personName) {
  faceDetailBody.innerHTML = "加载中...";
  openModal(detailModal);

  try {
    const response = await window.api.getFaceDetails(personName);
    const person = response.person || {};
    const zones = parseZones(person);
    const images = person.image_files || [];
    const role = parseRole(person);

    faceDetailBody.innerHTML = `
      <div class="detail-grid">
        <div class="detail-item">
          <label>姓名</label>
          <span style="font-size: 18px; font-weight: 600;">${
            person.person_name || personName
          }</span>
        </div>
        <div class="detail-item">
          <label>角色</label>
          <span class="badge badge--role">${role}</span>
        </div>
        <div class="detail-item">
          <label>授权区域数量</label>
          <span>${zones.length} 个区域</span>
        </div>
        <div class="detail-item">
          <label>人脸图像数量</label>
          <span>${images.length} 张</span>
        </div>
        <div class="detail-item" style="grid-column: 1 / -1;">
          <label>授权区域</label>
          <div style="margin-top: 6px;">
            ${
              zones.length
                ? zones
                    .map(
                      (z) =>
                        `<span class="badge" style="margin-right: 6px;">${z}</span>`
                    )
                    .join("")
                : '<span style="color: var(--text-secondary);">未配置授权区域</span>'
            }
          </div>
        </div>
        <div class="detail-item" style="grid-column: 1 / -1;">
          <label>备注</label>
          <div style="padding: var(--spacing-sm); background: var(--bg-secondary); border-radius: var(--border-radius); margin-top: 6px;">
            ${person.notes || person.metadata?.notes || "无备注"}
          </div>
        </div>
        <div class="detail-item">
          <label>注册时间</label>
          <span>${
            person.created_at
              ? new Date(person.created_at).toLocaleString()
              : "未知"
          }</span>
        </div>
        <div class="detail-item">
          <label>最近更新</label>
          <span>${
            person.updated_at
              ? new Date(person.updated_at).toLocaleString()
              : "-"
          }</span>
        </div>
      </div>
      <div style="margin-top: var(--spacing-lg)">
        <h4 style="margin-bottom: var(--spacing-sm)">人脸图像 (${
          images.length
        })</h4>
        <div class="image-preview-grid">
          ${
            images.length
              ? images
                  .map((img) => {
                    const src = window.api.getFaceImage(personName, img);
                    return `<img src="${src}" alt="${personName}" />`;
                  })
                  .join("")
              : '<div style="color: var(--text-secondary)">未上传图像</div>'
          }
        </div>
      </div>
    `;
  } catch (error) {
    console.error(error);
    faceDetailBody.innerHTML = `<div style="color: var(--danger-color)">加载详情失败，请稍后重试。</div>`;
  }
}

async function runFaceRecognition() {
  const file = recognizeFileInput.files?.[0];
  if (!file) {
    alert("请先上传测试图像");
    return;
  }

  recognizeResult.style.display = "block";
  recognizeResult.textContent = "识别中，请稍候...";

  try {
    const result = await window.api.recognizeFace(file);
    recognizeResult.innerHTML = `
      <div class="recognize-result">
        <div>识别状态：${result.status || "未知"}</div>
        <div>识别结果：${
          result.match || result.person_name || "未匹配到已登记人员"
        }</div>
        ${
          typeof result.confidence !== "undefined"
            ? `<div>置信度：${(result.confidence * 100).toFixed(2)}%</div>`
            : ""
        }
      </div>
    `;
  } catch (error) {
    console.error(error);
    recognizeResult.innerHTML = `<div class="recognize-result" style="background: rgba(239,68,68,0.1); color: #991b1b; border-color: rgba(239,68,68,0.2);">识别失败，请检查后端服务。</div>`;
  }
}

document
  .getElementById("btnAddFace")
  ?.addEventListener("click", () => openFaceModal("create"));
document
  .getElementById("btnAddFromEmpty")
  ?.addEventListener("click", () => openFaceModal("create"));
document.getElementById("btnSaveFace")?.addEventListener("click", saveFace);
document.getElementById("btnRefresh")?.addEventListener("click", loadFaces);
document
  .getElementById("btnRecognizeTest")
  ?.addEventListener("click", () => openModal(recognizeModal));
document
  .getElementById("btnRecognize")
  ?.addEventListener("click", runFaceRecognition);

document.getElementById("btnImportFaces")?.addEventListener("click", () => {
  alert("批量导入功能即将上线，敬请期待。");
});

searchInput?.addEventListener("input", () => applyFilters());

document.addEventListener("DOMContentLoaded", () => {
  loadFaces();
});
