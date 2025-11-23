      let currentTracker = "deaot";
      let currentMode = "point";
      let points = [];
      let boxes = [];
      let isDrawing = false;
      let startPoint = null;
      let canvas, ctx;
      let trackingInitialized = false;
      let isPlaying = false;
      let currentFrame = 0;
      let totalFrames = 0;
      let videoSource = null;
      let performanceChart = null;
      let fpsData = [];
      let frameData = [];
       let currentVideo = null;
       let animationFrameId = null;
       let currentTrackingObjects = []; // 保存当前帧的跟踪对象
       let trackingHistory = {}; // 保存每个对象的轨迹历史 {id: [[x, y], ...]}

       // 媒体源相关
       let mediaSourceType = null; // 'file', 'webcam', 'ipcamera'
      let webcamStream = null;
      let ipCameraWs = null;
      let webcamVideo = null;

      // 性能监控
      let lastFrameTime = Date.now();
      let frameCount = 0;
      let fpsSum = 0;

      // ============================================================================
      // 初始�?      // ============================================================================
      document.addEventListener("DOMContentLoaded", () => {
        canvas = document.getElementById("canvas");
        ctx = canvas.getContext("2d");

        initializeCanvas();
        bindEvents();
        initPerformanceChart();

        addLog("系统初始化完�?, "success");
      });

      function initializeCanvas() {
        canvas.width = 1280;
        canvas.height = 720;
        ctx.fillStyle = "#1a1a1a";
        ctx.fillRect(0, 0, canvas.width, canvas.height);

        ctx.fillStyle = "white";
        ctx.font = "24px Arial";
        ctx.textAlign = "center";
        ctx.fillText(
          "📸 上传视频或图像开始跟�?,
          canvas.width / 2,
          canvas.height / 2
        );

        updateResolutionDisplay();

        // 初始化时禁用所有控制按�?        document.getElementById("btnInitialize").disabled = true;
        document.getElementById("btnPlayPause").disabled = true;
        document.getElementById("btnPrevFrame").disabled = true;
        document.getElementById("btnNextFrame").disabled = true;
        document.getElementById("btnStop").disabled = true;
      }

      // ============================================================================
      // 事件绑定
      // ============================================================================
      function bindEvents() {
        // 跟踪器选择
        document.querySelectorAll(".tracker-option").forEach((el) => {
          el.addEventListener("click", () => {
            document
              .querySelectorAll(".tracker-option")
              .forEach((e) => e.classList.remove("active"));
            el.classList.add("active");
            currentTracker = el.dataset.tracker;
            addLog(`切换到跟踪器: ${currentTracker}`, "info");
          });
        });

        // 提示方式选择
        document.querySelectorAll(".prompt-mode").forEach((el) => {
          el.addEventListener("click", () => {
            document
              .querySelectorAll(".prompt-mode")
              .forEach((e) => e.classList.remove("active"));
            el.classList.add("active");
            currentMode = el.dataset.mode;

            document.getElementById("textInputGroup").style.display =
              currentMode === "text" ? "block" : "none";

            updateInstructions();
            clearMarkers();
            addLog(`切换到提示模�? ${currentMode}`, "info");
          });
        });

        // 媒体源选择按钮
        document
          .getElementById("btnUploadFile")
          .addEventListener("click", showFileUpload);
        document
          .getElementById("btnWebcam")
          .addEventListener("click", startWebcam);
        document
          .getElementById("btnIPCamera")
          .addEventListener("click", showIPCameraConfig);
        document
          .getElementById("btnConnectIPCamera")
          .addEventListener("click", connectIPCamera);

        // 文件上传
        const uploadArea = document.getElementById("uploadArea");
        const fileInput = document.getElementById("fileInput");

        uploadArea.addEventListener("click", () => fileInput.click());
        fileInput.addEventListener("change", handleFileSelect);

        uploadArea.addEventListener("dragover", (e) => {
          e.preventDefault();
          uploadArea.classList.add("dragover");
        });

        uploadArea.addEventListener("dragleave", () => {
          uploadArea.classList.remove("dragover");
        });

        uploadArea.addEventListener("drop", (e) => {
          e.preventDefault();
          uploadArea.classList.remove("dragover");
          const file = e.dataTransfer.files[0];
          if (file) handleFile(file);
        });

        // 画布交互
        canvas.addEventListener("click", handleCanvasClick);
        canvas.addEventListener("mousedown", handleMouseDown);
        canvas.addEventListener("mousemove", handleMouseMove);
        canvas.addEventListener("mouseup", handleMouseUp);
        canvas.addEventListener("contextmenu", (e) => {
          e.preventDefault();
          handleCanvasClick(e, true);
        });

        // 按钮事件
        document
          .getElementById("btnInitialize")
          .addEventListener("click", initializeTracking);
        document
          .getElementById("btnClearPoints")
          .addEventListener("click", clearMarkers);
        document.getElementById("btnReset").addEventListener("click", resetAll);

        // 视频控制
        document
          .getElementById("btnPlayPause")
          .addEventListener("click", togglePlayPause);
        document
          .getElementById("btnPrevFrame")
          .addEventListener("click", prevFrame);
        document
          .getElementById("btnNextFrame")
          .addEventListener("click", nextFrame);
        document.getElementById("btnStop").addEventListener("click", stopVideo);

        // 进度�?        document
          .getElementById("progressBar")
          .addEventListener("click", handleProgressClick);
      }

      // ============================================================================
      // 文件处理
      // ============================================================================
      function handleFileSelect(e) {
        const file = e.target.files[0];
        if (file) handleFile(file);
      }

      function handleFile(file) {
        addLog(`加载文件: ${file.name}`, "info");

        const reader = new FileReader();
        reader.onload = (e) => {
          const fileType = file.type;

          if (fileType.startsWith("image/")) {
            loadImage(e.target.result);
          } else if (fileType.startsWith("video/")) {
            loadVideo(e.target.result);
          }
        };
        reader.readAsDataURL(file);
      }

      function loadImage(src) {
        const img = new Image();
        img.onload = () => {
          canvas.width = img.width;
          canvas.height = img.height;
          ctx.drawImage(img, 0, 0);
          videoSource = img;
          totalFrames = 1; // 单帧图像
          currentFrame = 0;
          updateResolutionDisplay();
          addLog("图像加载成功", "success");

          // 启用初始化按�?          document.getElementById("btnInitialize").disabled = false;
        };
        img.onerror = () => {
          addLog("图像加载失败", "error");
        };
        img.src = src;
      }

      function loadVideo(src) {
        if (currentVideo) {
          currentVideo.pause();
          currentVideo = null;
        }

        currentVideo = document.createElement("video");
        currentVideo.src = src;
        currentVideo.preload = "auto";

        currentVideo.onloadedmetadata = () => {
          canvas.width = currentVideo.videoWidth;
          canvas.height = currentVideo.videoHeight;
          totalFrames = Math.floor(currentVideo.duration * 30); // 假设30fps
          currentFrame = 0;
          updateTimeDisplay();
          updateResolutionDisplay();

          // 显示第一�?          currentVideo.currentTime = 0;
          currentVideo.onseeked = () => {
            ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
            currentVideo.onseeked = null; // 只执行一�?          };

          addLog(
            `视频加载成功: ${currentVideo.duration.toFixed(
              1
            )}�? ${totalFrames}帧`,
            "success"
          );

          // 启用所有控制按�?          document.getElementById("btnInitialize").disabled = false;
          document.getElementById("btnPlayPause").disabled = false;
          document.getElementById("btnPrevFrame").disabled = false;
          document.getElementById("btnNextFrame").disabled = false;
          document.getElementById("btnStop").disabled = false;
        };

        currentVideo.onerror = () => {
          addLog("视频加载失败", "error");
          alert("无法加载视频文件，请确保文件格式正确（支持MP4, WebM, OGG�?);
        };

        currentVideo.load();
        videoSource = currentVideo;
      }

      // ============================================================================
      // 画布交互
      // ============================================================================
      function handleCanvasClick(e, isRightClick = false) {
        if (currentMode !== "point") return;

        const rect = canvas.getBoundingClientRect();
        const x = (e.clientX - rect.left) / rect.width;
        const y = (e.clientY - rect.top) / rect.height;

        const label = isRightClick ? 0 : 1;
        points.push({ x, y, label });

        redrawCanvas();
        drawPoint(x, y, label);

        addLog(
          `添加${label ? "前景" : "背景"}�? (${(x * 100).toFixed(1)}%, ${(
            y * 100
          ).toFixed(1)}%)`,
          "info"
        );
      }

      function handleMouseDown(e) {
        if (currentMode !== "box") return;

        isDrawing = true;
        const rect = canvas.getBoundingClientRect();
        startPoint = {
          x: (e.clientX - rect.left) / rect.width,
          y: (e.clientY - rect.top) / rect.height,
        };
      }

      function handleMouseMove(e) {
        if (!isDrawing || currentMode !== "box") return;

        redrawCanvas();

        const rect = canvas.getBoundingClientRect();
        const currentX = (e.clientX - rect.left) / rect.width;
        const currentY = (e.clientY - rect.top) / rect.height;

        drawBox(startPoint.x, startPoint.y, currentX, currentY, "temp");
      }

      function handleMouseUp(e) {
        if (!isDrawing || currentMode !== "box") return;

        const rect = canvas.getBoundingClientRect();
        const endX = (e.clientX - rect.left) / rect.width;
        const endY = (e.clientY - rect.top) / rect.height;

        boxes.push({
          x1: Math.min(startPoint.x, endX),
          y1: Math.min(startPoint.y, endY),
          x2: Math.max(startPoint.x, endX),
          y2: Math.max(startPoint.y, endY),
        });

        isDrawing = false;
        redrawCanvas();
        addLog(`添加边界�? ${boxes.length}个`, "info");
      }

      // ============================================================================
      // 绘制函数
      // ============================================================================
      function drawPoint(x, y, label) {
        const px = x * canvas.width;
        const py = y * canvas.height;

        ctx.beginPath();
        ctx.arc(px, py, 6, 0, 2 * Math.PI);
        ctx.fillStyle = label === 1 ? "#4caf50" : "#f44336";
        ctx.fill();
        ctx.strokeStyle = "white";
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      function drawBox(x1, y1, x2, y2, type = "permanent") {
        const px1 = x1 * canvas.width;
        const py1 = y1 * canvas.height;
        const px2 = x2 * canvas.width;
        const py2 = y2 * canvas.height;

        ctx.strokeStyle =
          type === "temp" ? "rgba(33, 150, 243, 0.5)" : "#2196f3";
        ctx.lineWidth = 3;
        ctx.strokeRect(px1, py1, px2 - px1, py2 - py1);
      }

      function redrawCanvas() {
        if (videoSource) {
          ctx.drawImage(videoSource, 0, 0, canvas.width, canvas.height);
        } else {
          ctx.fillStyle = "#1a1a1a";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
        }

        // 只在未初始化跟踪时绘制初始标注
        if (!trackingInitialized) {
          points.forEach((p) => drawPoint(p.x, p.y, p.label));
          boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
        }
      }

      // ============================================================================
      // API 调用
      // ============================================================================
      async function initializeTracking() {
        if (currentMode === "point" && points.length === 0) {
          alert("请先在图像上点击标记对象�?);
          return;
        }

        if (currentMode === "box" && boxes.length === 0) {
          alert("请先在图像上拖拽框选对象！");
          return;
        }

        if (currentMode === "text") {
          const text = document.getElementById("textPromptInput").value.trim();
          if (!text) {
            alert("请输入文本描述！");
            return;
          }
        }

        updateStatus("tracking", "正在初始�?..");
        addLog("开始初始化跟踪...", "info");

        try {
          const requestData = {
            tracker_type: currentTracker,
            prompt_type: currentMode,
            frame_data: canvas.toDataURL("image/png"),
          };

          if (currentMode === "point") {
            requestData.point_prompt = {
              coords: points.map((p) => [p.x, p.y]),
              labels: points.map((p) => p.label),
            };
          } else if (currentMode === "box") {
            requestData.box_prompt = {
              boxes: boxes.map((b) => [b.x1, b.y1, b.x2, b.y2]),
            };
          } else if (currentMode === "text") {
            requestData.text_prompt = {
              text: document.getElementById("textPromptInput").value,
            };
          }

          const response = await fetch(
            "/api/v1/video/advanced/initialize_tracking",
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(requestData),
            }
          );

          const result = await response.json();

           if (result.success) {
             trackingInitialized = true;
             // 清空初始标注（重要！）
             points = [];
             boxes = [];
             trackingHistory = {}; // 重置轨迹历史
             
             updateStatus("ready", `已跟踪 ${result.object_count} 个对象`);
             displayObjects(result.object_count);
             document.getElementById("objectCount").textContent =
               result.object_count;
             addLog(`跟踪初始化成功：${result.object_count}个对象`, "success");

             // 重新绘制画布（清除初始标注）
             if (currentVideo) {
               currentVideo.currentTime = currentFrame / 30;
               await new Promise((resolve) => {
                 currentVideo.onseeked = () => {
                   resolve();
                   currentVideo.onseeked = null;
                 };
               });
               ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
             } else if (videoSource && videoSource.tagName === 'IMG') {
               ctx.drawImage(videoSource, 0, 0, canvas.width, canvas.height);
             }

             if (result.mask_preview) {
               await displayMaskPreview(result.mask_preview);
             }
           } else {
            throw new Error(result.message || "初始化失�?);
          }
        } catch (error) {
          console.error("初始化失�?", error);
          alert("初始化失�? " + error.message);
          updateStatus("idle", "等待初始�?);
          addLog(`初始化失�? ${error.message}`, "error");
        }
      }

      // ============================================================================
      // 视频控制
      // ============================================================================
      function togglePlayPause() {
        if (!currentVideo) {
          addLog("请先加载视频", "warning");
          return;
        }

        isPlaying = !isPlaying;
        document.getElementById("btnPlayPause").textContent = isPlaying
          ? "⏸️"
          : "▶️";

        if (isPlaying) {
          playVideo();
          addLog("开始播�?, "info");
        } else {
          if (animationFrameId) {
            cancelAnimationFrame(animationFrameId);
            animationFrameId = null;
          }
          addLog("暂停播放", "info");
        }
      }

      async function playVideo() {
        if (!isPlaying || !currentVideo) return;

        try {
          const targetTime = currentFrame / 30;
          
          // 只有当时间变化较大时才设置currentTime
          if (Math.abs(currentVideo.currentTime - targetTime) > 0.1) {
            currentVideo.currentTime = targetTime;
            
            // 等待视频seek完成，使用seeked事件，带超时和降级策略
            try {
              await new Promise((resolve, reject) => {
                let resolved = false;
                const timeout = setTimeout(() => {
                  if (!resolved) {
                    resolved = true;
                    // 超时后检查是否已经接近目标位置，如果是则继续
                    if (Math.abs(currentVideo.currentTime - targetTime) < 0.2) {
                      resolve();
                    } else {
                      // 降级：直接继续，不等待seek完成
                      console.warn("视频seek超时，但继续播放");
                      resolve();
                    }
                  }
                }, 2000); // 增加到2秒超时
                
                const onSeeked = () => {
                  if (!resolved) {
                    resolved = true;
                    clearTimeout(timeout);
                    currentVideo.removeEventListener("seeked", onSeeked);
                    resolve();
                  }
                };
                
                // 如果视频已经准备好
                if (currentVideo.readyState >= 2) {
                  // 检查是否已经在目标位置
                  if (Math.abs(currentVideo.currentTime - targetTime) < 0.01) {
                    resolved = true;
                    clearTimeout(timeout);
                    resolve();
                  } else {
                    // 监听seeked事件
                    currentVideo.addEventListener("seeked", onSeeked, { once: true });
                    // 同时使用轮询作为降级方案
                    const checkInterval = setInterval(() => {
                      if (Math.abs(currentVideo.currentTime - targetTime) < 0.05) {
                        if (!resolved) {
                          resolved = true;
                          clearTimeout(timeout);
                          clearInterval(checkInterval);
                          currentVideo.removeEventListener("seeked", onSeeked);
                          resolve();
                        }
                      }
                    }, 50); // 每50ms检查一次
                    
                    // 清理轮询
                    setTimeout(() => {
                      clearInterval(checkInterval);
                    }, 2000);
                  }
                } else {
                  // 如果视频还没准备好，等待loadeddata
                  currentVideo.addEventListener("loadeddata", () => {
                    currentVideo.addEventListener("seeked", onSeeked, { once: true });
                  }, { once: true });
                }
              });
            } catch (seekError) {
              // seek失败不影响播放，记录警告并继续
              console.warn("视频seek失败，继续播放:", seekError);
            }
          }

          // 绘制当前帧（即使seek未完成也尝试绘制）
          try {
            ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
          } catch (drawError) {
            // 如果绘制失败，等待一小段时间后重试
            await new Promise(resolve => setTimeout(resolve, 50));
            try {
              ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
            } catch (retryError) {
              console.warn("无法绘制视频帧:", retryError);
            }
          }

           // 先绘制上一帧的跟踪结果（如果有）
           if (trackingInitialized && currentTrackingObjects && currentTrackingObjects.length > 0) {
             // 绘制轨迹历史
             drawTrackingTrajectories();
             
             // 绘制跟踪框
             currentTrackingObjects.forEach((obj) => {
               if (obj.box && obj.id !== undefined && obj.confidence !== undefined) {
                 drawTrackingBox(obj.box, obj.id, obj.confidence);
               }
             });
           } else if (!trackingInitialized) {
             // 未初始化跟踪时，才绘制初始标注
             points.forEach((p) => drawPoint(p.x, p.y, p.label));
             boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
           }

           // 如果已初始化跟踪，异步调用后端API获取跟踪结果（不阻塞播放）
           if (trackingInitialized) {
            // 使用setTimeout让API调用不阻塞下一帧的渲染
            setTimeout(async () => {
              if (!isPlaying) return; // 检查是否还在播放
              
              try {
                const frameData = canvas.toDataURL("image/png");
                const response = await fetch(
                  "/api/v1/video/advanced/track_frame",
                  {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                      frame_data: frameData,
                      frame_idx: currentFrame,
                    }),
                  }
                );

                 if (response.ok && isPlaying) {
                   const result = await response.json();
                   if (result.success) {
                     // 保存跟踪结果供下一帧使用
                     currentTrackingObjects = result.objects || [];
                     
                     // 更新轨迹历史
                     if (result.objects && result.objects.length > 0) {
                       result.objects.forEach((obj) => {
                         if (obj.center && obj.id !== undefined) {
                           if (!trackingHistory[obj.id]) {
                             trackingHistory[obj.id] = [];
                           }
                           trackingHistory[obj.id].push([obj.center[0], obj.center[1]]);
                           // 限制轨迹历史长度（保留最近50个点）
                           if (trackingHistory[obj.id].length > 50) {
                             trackingHistory[obj.id].shift();
                           }
                         }
                       });
                     }
                     
                     // 更新跟踪对象信息
                     updateTrackedObjects(result.objects);

                     // 重新绘制当前帧和跟踪框（确保跟踪框显示）
                     if (isPlaying && currentVideo) {
                       try {
                         // 先绘制视频帧
                         ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
                         
                         // 显示掩码叠加（如果有）
                         if (result.mask_overlay) {
                           await displayMaskOverlay(result.mask_overlay);
                         }
                         
                         // 绘制轨迹历史
                         drawTrackingTrajectories();
                         
                         // 绘制跟踪框
                         if (result.objects && result.objects.length > 0) {
                           result.objects.forEach((obj) => {
                             if (obj.box && obj.id !== undefined && obj.confidence !== undefined) {
                               drawTrackingBox(obj.box, obj.id, obj.confidence);
                             }
                           });
                         }
                         // 注意：跟踪模式下不再绘制初始标注的点框
                       } catch (redrawError) {
                         console.warn("重绘跟踪框失败:", redrawError);
                       }
                     }
                   }
                 }
              } catch (apiError) {
                console.error("跟踪API调用失败:", apiError);
                // 降级：仅重绘标记
                if (isPlaying) {
                  points.forEach((p) => drawPoint(p.x, p.y, p.label));
                  boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
                }
              }
            }, 0);
           } else {
             // 未初始化跟踪，仅重绘标记
             if (!trackingInitialized) {
               points.forEach((p) => drawPoint(p.x, p.y, p.label));
               boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
             }
             currentTrackingObjects = []; // 清空跟踪对象
           }

          currentFrame++;
          if (currentFrame >= totalFrames) {
            currentFrame = 0;
            isPlaying = false;
            document.getElementById("btnPlayPause").textContent = "▶️";
            addLog("视频播放完成", "info");
            return;
          }

          updateTimeDisplay();
          updateProgressBar();
          updateFPS();

          // 继续下一帧
          animationFrameId = requestAnimationFrame(playVideo);
        } catch (error) {
          console.error("播放视频时出错:", error);
          addLog(`播放错误: ${error.message}`, "error");
          isPlaying = false;
          document.getElementById("btnPlayPause").textContent = "▶️";
        }
      }

      function prevFrame() {
        if (currentFrame > 0) {
          currentFrame--;
          updateFrame();
          addLog(`跳转到第 ${currentFrame} 帧`, "info");
        }
      }

      function nextFrame() {
        if (currentFrame < totalFrames - 1) {
          currentFrame++;
          updateFrame();
          addLog(`跳转到第 ${currentFrame} 帧`, "info");
        }
      }

      function stopVideo() {
        stopAllMediaSources();
        document.getElementById("btnPlayPause").textContent = "▶️";
        currentTrackingObjects = []; // 清空跟踪对象

        // 重绘当前�?        if (currentVideo && !isNaN(currentVideo.currentTime)) {
          currentVideo.currentTime = 0;
          updateFrame();
        } else {
          initializeCanvas();
        }

        addLog("停止播放", "info");
      }

      async function updateFrame() {
        if (!currentVideo) return;

        currentVideo.currentTime = currentFrame / 30;

        // 等待视频seek完成
        await new Promise((resolve) => {
          currentVideo.onseeked = () => {
            resolve();
            currentVideo.onseeked = null;
          };
        });

        ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);

        // 先绘制上一帧的跟踪结果（如果有）
        if (currentTrackingObjects && currentTrackingObjects.length > 0) {
          currentTrackingObjects.forEach((obj) => {
            if (obj.box && obj.id !== undefined && obj.confidence !== undefined) {
              drawTrackingBox(obj.box, obj.id, obj.confidence);
            }
          });
        }

        // 如果已初始化跟踪，获取当前帧的跟踪结�?        if (trackingInitialized) {
          try {
            const frameData = canvas.toDataURL("image/png");
            const response = await fetch("/api/v1/video/advanced/track_frame", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                frame_data: frameData,
                frame_idx: currentFrame,
              }),
            });

             if (response.ok) {
               const result = await response.json();
               if (result.success && result.objects) {
                 // 保存跟踪结果
                 currentTrackingObjects = result.objects;
                 
                 // 更新轨迹历史
                 if (result.objects && result.objects.length > 0) {
                   result.objects.forEach((obj) => {
                     if (obj.center && obj.id !== undefined) {
                       if (!trackingHistory[obj.id]) {
                         trackingHistory[obj.id] = [];
                       }
                       trackingHistory[obj.id].push([obj.center[0], obj.center[1]]);
                       // 限制轨迹历史长度
                       if (trackingHistory[obj.id].length > 50) {
                         trackingHistory[obj.id].shift();
                       }
                     }
                   });
                 }
                 
                 // 重新绘制当前帧和跟踪框
                 ctx.drawImage(currentVideo, 0, 0, canvas.width, canvas.height);
                 
                 // 显示掩码叠加（如果有）
                 if (result.mask_overlay) {
                   await displayMaskOverlay(result.mask_overlay);
                 }
                 
                 // 绘制轨迹历史
                 drawTrackingTrajectories();
                 
                 // 绘制跟踪框
                 result.objects.forEach((obj) => {
                   if (obj.box && obj.id !== undefined && obj.confidence !== undefined) {
                     drawTrackingBox(obj.box, obj.id, obj.confidence);
                   }
                 });
                 updateTrackedObjects(result.objects);
               }
             }
          } catch (error) {
            console.error("获取跟踪结果失败:", error);
          }
        } else {
          // 未初始化跟踪，重绘标�?          points.forEach((p) => drawPoint(p.x, p.y, p.label));
          boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
          currentTrackingObjects = []; // 清空跟踪对象
        }

        updateTimeDisplay();
        updateProgressBar();
      }

      function handleProgressClick(e) {
        const rect = e.currentTarget.getBoundingClientRect();
        const percent = (e.clientX - rect.left) / rect.width;
        currentFrame = Math.floor(percent * totalFrames);
        updateFrame();
      }

      function updateProgressBar() {
        const percent = (currentFrame / totalFrames) * 100;
        document.getElementById("progressFill").style.width = percent + "%";
      }

      function updateTimeDisplay() {
        const current = formatTime(currentFrame / 30);
        const total = formatTime(totalFrames / 30);
        document.getElementById("currentTime").textContent = current;
        document.getElementById("totalTime").textContent = total;
        document.getElementById("frameDisplay").textContent = currentFrame;
      }

      function formatTime(seconds) {
        const mins = Math.floor(seconds / 60);
        const secs = Math.floor(seconds % 60);
        return `${String(mins).padStart(2, "0")}:${String(secs).padStart(
          2,
          "0"
        )}`;
      }

      function updateFPS() {
        const now = Date.now();
        const delta = now - lastFrameTime;
        const fps = Math.round(1000 / delta);

        document.getElementById("fpsDisplay").textContent = fps;
        document.getElementById("processedFrames").textContent = currentFrame;

        frameCount++;
        fpsSum += fps;
        document.getElementById("avgFps").textContent = Math.round(
          fpsSum / frameCount
        );

        // 更新性能图表
        updatePerformanceChart(fps);

        lastFrameTime = now;
      }

      function updateResolutionDisplay() {
        document.getElementById(
          "resolutionDisplay"
        ).textContent = `${canvas.width}x${canvas.height}`;
      }

      // ============================================================================
      // 性能图表
      // ============================================================================
      function initPerformanceChart() {
        const chartCanvas = document.getElementById("performanceChart");
        const isDark =
          document.documentElement.getAttribute("data-theme") === "dark";

        performanceChart = new Chart(chartCanvas, {
          type: "line",
          data: {
            labels: [],
            datasets: [
              {
                label: "FPS",
                data: [],
                borderColor: "#667eea",
                backgroundColor: "rgba(102, 126, 234, 0.1)",
                tension: 0.4,
                fill: true,
              },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
              legend: {
                display: false,
              },
            },
            scales: {
              y: {
                beginAtZero: true,
                max: 60,
                grid: {
                  color: isDark ? "#404040" : "#e0e0e0",
                },
                ticks: {
                  color: isDark ? "#b0b0b0" : "#666666",
                },
              },
              x: {
                display: false,
              },
            },
          },
        });
      }

      function updatePerformanceChart(fps) {
        if (!performanceChart) return;

        const data = performanceChart.data;
        data.labels.push("");
        data.datasets[0].data.push(fps);

        if (data.labels.length > 30) {
          data.labels.shift();
          data.datasets[0].data.shift();
        }

        performanceChart.update("none");
      }

      // ============================================================================
      // 对象显示
      // ============================================================================
      function displayObjects(count) {
        const panel = document.getElementById("objectsPanel");
        panel.innerHTML = "";

        for (let i = 1; i <= count; i++) {
          const item = document.createElement("div");
          item.className = "object-item";
          item.id = `object-${i}`;
          item.innerHTML = `
            <div class="object-header">
              <span class="object-id">对象 #${i}</span>
              <span class="object-badge">跟踪�?/span>
            </div>
            <div class="object-details">
              <div class="detail-item">
                <span class="detail-label">位置:</span>
                <span class="detail-value" id="obj-${i}-pos">-</span>
              </div>
              <div class="detail-item">
                <span class="detail-label">大小:</span>
                <span class="detail-value" id="obj-${i}-size">-</span>
              </div>
              <div class="detail-item">
                <span class="detail-label">置信�?</span>
                <span class="detail-value" id="obj-${i}-conf">-</span>
              </div>
              <div class="detail-item">
                <span class="detail-label">面积:</span>
                <span class="detail-value" id="obj-${i}-area">-</span>
              </div>
            </div>
          `;
          panel.appendChild(item);
        }
      }

      function updateTrackedObjects(objects) {
        if (!objects || objects.length === 0) return;

        objects.forEach((obj, index) => {
          const objId = obj.id || index + 1;

          // 更新位置
          const posEl = document.getElementById(`obj-${objId}-pos`);
          if (posEl && obj.center) {
            posEl.textContent = `(${obj.center[0]}, ${obj.center[1]})`;
          }

          // 更新大小
          const sizeEl = document.getElementById(`obj-${objId}-size`);
          if (sizeEl && obj.box) {
            const width = Math.round(obj.box[2] - obj.box[0]);
            const height = Math.round(obj.box[3] - obj.box[1]);
            sizeEl.textContent = `${width}x${height}`;
          }

          // 更新置信�?          const confEl = document.getElementById(`obj-${objId}-conf`);
          if (confEl && obj.confidence !== undefined) {
            confEl.textContent = `${(obj.confidence * 100).toFixed(1)}%`;
          }

          // 更新面积
          const areaEl = document.getElementById(`obj-${objId}-area`);
          if (areaEl && obj.area) {
            areaEl.textContent = `${obj.area} px`;
          }
        });
      }

      function drawTrackingBox(box, trackerId, confidence) {
        const [x1, y1, x2, y2] = box;

        // 绘制边界�?        ctx.strokeStyle = "#00ff00";
        ctx.lineWidth = 3;
        ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);

        // 绘制标签背景
        const label = `ID:${trackerId} ${(confidence * 100).toFixed(0)}%`;
        ctx.font = "14px Arial";
        const textWidth = ctx.measureText(label).width;

        ctx.fillStyle = "rgba(0, 255, 0, 0.8)";
        ctx.fillRect(x1, y1 - 25, textWidth + 10, 25);

        // 绘制标签文字
        ctx.fillStyle = "#000";
        ctx.fillText(label, x1 + 5, y1 - 8);
      }

      function displayMaskPreview(maskData) {
        return new Promise((resolve, reject) => {
          const img = new Image();
          img.onload = () => {
            try {
              ctx.globalAlpha = 0.5;
              ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
              ctx.globalAlpha = 1.0;
              resolve();
            } catch (error) {
              reject(error);
            }
          };
          img.onerror = () => {
            reject(new Error("无法加载掩码图像"));
          };
          img.src = maskData;
        });
      }

       function displayMaskOverlay(maskData) {
         return new Promise((resolve, reject) => {
           const img = new Image();
           img.onload = () => {
             try {
               // 使用混合模式叠加掩码
               ctx.globalAlpha = 0.4;
               ctx.globalCompositeOperation = 'source-over';
               ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
               ctx.globalAlpha = 1.0;
               ctx.globalCompositeOperation = 'source-over';
               resolve();
             } catch (error) {
               reject(error);
             }
           };
           img.onerror = () => {
             reject(new Error("无法加载掩码图像"));
           };
           img.src = maskData;
         });
       }

       function drawTrackingTrajectories() {
         // 绘制每个对象的轨迹历史
         Object.keys(trackingHistory).forEach((trackId) => {
           const trajectory = trackingHistory[trackId];
           if (trajectory.length < 2) return;

           // 根据trackId生成颜色
           const hue = (parseInt(trackId) * 137.508) % 360;
           ctx.strokeStyle = `hsl(${hue}, 70%, 50%)`;
           ctx.lineWidth = 2;
           ctx.beginPath();

           // 绘制轨迹线
           for (let i = 0; i < trajectory.length - 1; i++) {
             const [x1, y1] = trajectory[i];
             const [x2, y2] = trajectory[i + 1];
             
             if (i === 0) {
               ctx.moveTo(x1, y1);
             }
             ctx.lineTo(x2, y2);
           }
           ctx.stroke();

           // 绘制轨迹点
           trajectory.forEach(([x, y], index) => {
             ctx.fillStyle = `hsl(${hue}, 70%, 50%)`;
             ctx.beginPath();
             ctx.arc(x, y, 3, 0, 2 * Math.PI);
             ctx.fill();
           });
         });
       }

      // ============================================================================
      // 日志系统
      // ============================================================================
      function addLog(message, type = "info") {
        const logContent = document.getElementById("logContent");
        const entry = document.createElement("div");
        entry.className = `log-entry ${type}`;

        const now = new Date();
        const time = now.toLocaleTimeString("zh-CN", { hour12: false });

        entry.innerHTML = `
          <span class="log-time">[${time}]</span>
          <span>${message}</span>
        `;

        logContent.appendChild(entry);
        logContent.scrollTop = logContent.scrollHeight;

        // 限制日志条数
        if (logContent.children.length > 50) {
          logContent.removeChild(logContent.firstChild);
        }
      }

      function clearLogs() {
        document.getElementById("logContent").innerHTML = "";
        addLog("日志已清�?, "info");
      }

      // ============================================================================
      // 主题切换
      // ============================================================================
      // 全局变量：当前处理模�?      let currentProcessingMode = "tracking"; // "tracking" �?"monitor"

      // 切换处理模式
      function switchMode(mode) {
        currentProcessingMode = mode;

        // 更新按钮状�?        const btnTracking = document.getElementById("btnModeTracking");
        const btnMonitor = document.getElementById("btnModeMonitor");
        const modeDesc = document.getElementById("modeDescription");

        if (mode === "tracking") {
          btnTracking.classList.remove("btn-secondary");
          btnTracking.classList.add("btn-primary", "active");
          btnMonitor.classList.remove("btn-primary", "active");
          btnMonitor.classList.add("btn-secondary");
          modeDesc.textContent =
            "交互跟踪模式：通过点、框、文本提示进行精确的对象跟踪";

          // 显示跟踪器和提示方式选择
          document.getElementById("sectionTracker").style.display = "block";
          document.getElementById("sectionMonitorFeatures").style.display =
            "none";
          const promptSection = document.querySelector(
            ".section .section-title"
          ).parentElement;
          if (
            promptSection &&
            promptSection.querySelector(".section-title").textContent ===
              "提示方式"
          ) {
            promptSection.style.display = "block";
          }
        } else {
          btnMonitor.classList.remove("btn-secondary");
          btnMonitor.classList.add("btn-primary", "active");
          btnTracking.classList.remove("btn-primary", "active");
          btnTracking.classList.add("btn-secondary");
          modeDesc.textContent =
            "实时监控模式：自动进行目标检测、人脸识别、区域监控和事件生成";

          // 隐藏跟踪器和提示方式选择，显示监控功�?          document.getElementById("sectionTracker").style.display = "none";
          document.getElementById("sectionMonitorFeatures").style.display =
            "block";
          // 隐藏提示方式选择区域
          const sections = document.querySelectorAll(".section");
          sections.forEach((section) => {
            const title = section.querySelector(".section-title");
            if (title && title.textContent === "提示方式") {
              section.style.display = "none";
            }
          });
        }

        addLog(
          `已切换到${mode === "tracking" ? "交互跟踪" : "实时监控"}模式`,
          "info"
        );
      }

      function toggleTheme() {
        const html = document.documentElement;
        const currentTheme = html.getAttribute("data-theme");
        const newTheme = currentTheme === "dark" ? "" : "dark";

        html.setAttribute("data-theme", newTheme);
        localStorage.setItem("theme", newTheme);

        // 重新初始化图表以更新颜色
        if (performanceChart) {
          performanceChart.destroy();
          initPerformanceChart();
        }

        addLog(`切换�?{newTheme === "dark" ? "深色" : "浅色"}主题`, "info");
      }

      // 加载保存的主�?      const savedTheme = localStorage.getItem("theme");
      if (savedTheme) {
        document.documentElement.setAttribute("data-theme", savedTheme);
      }

      // ============================================================================
      // 设置对话�?      // ============================================================================
      function showSettings() {
        addLog("打开设置面板", "info");
        alert(
          "设置功能开发中...\n\n可配置项:\n- 跟踪参数\n- 性能优化\n- 显示选项\n- 导出设置"
        );
      }

      // ============================================================================
      // 辅助函数
      // ============================================================================
      function updateInstructions() {
        const instructions = {
          point:
            "点击图像上的点来标记对象<br>�?左键: 前景�?(绿色)<br>�?右键: 背景�?(红色)",
          box: "拖拽鼠标在图像上框选对象区�?br>�?可以框选多个对�?br>�?支持多目标同时跟�?,
          text: '在输入框中输入文本描�?br>�?例如: "穿红色衣服的�?<br>�?系统会自动检测并分割',
        };
        document.getElementById("instructionsText").innerHTML =
          instructions[currentMode];
      }

      function updateStatus(status, text) {
        const indicator = document.querySelector(".status-indicator");
        indicator.className = "status-indicator " + status;
        document.getElementById("statusText").textContent = text;
        document.getElementById("systemStatus").textContent = text;
      }

      function clearMarkers() {
        points = [];
        boxes = [];
        redrawCanvas();
        addLog("清除所有标�?, "info");
      }

      function resetAll() {
        clearMarkers();
        stopAllMediaSources();

        frameCount = 0;
        fpsSum = 0;
        totalFrames = 0;
        mediaSourceType = null;

        updateStatus("idle", "等待初始�?);
        document.getElementById("objectsPanel").innerHTML =
          '<div style="text-align: center; color: var(--text-tertiary); font-size: 13px; padding: 20px;">尚未初始化跟�?/div>';

        document.getElementById("objectCount").textContent = "0";
        document.getElementById("avgFps").textContent = "0";
        document.getElementById("processedFrames").textContent = "0";
        document.getElementById("btnPlayPause").textContent = "▶️";

        // 隐藏所有媒体源配置
        document.getElementById("uploadArea").style.display = "none";
        document.getElementById("ipCameraConfig").style.display = "none";

        initializeCanvas();
        addLog("系统已重�?, "warning");
      }

      // 更新CPU使用率（模拟�?      setInterval(() => {
        const usage = Math.floor(Math.random() * 30 + 20);
        document.getElementById("cpuUsage").textContent = usage + "%";
      }, 2000);

      // ============================================================================
      // 媒体源管�?      // ============================================================================
      function showFileUpload() {
        document.getElementById("uploadArea").style.display = "block";
        document.getElementById("ipCameraConfig").style.display = "none";
        stopAllMediaSources();
        mediaSourceType = "file";
        addLog("切换到文件上传模�?, "info");
      }

      async function startWebcam() {
        document.getElementById("uploadArea").style.display = "none";
        document.getElementById("ipCameraConfig").style.display = "none";

        stopAllMediaSources();
        mediaSourceType = "webcam";

        try {
          addLog("正在请求摄像头访问权�?..", "info");

          // 请求摄像头权�?          webcamStream = await navigator.mediaDevices.getUserMedia({
            video: {
              width: { ideal: 1280 },
              height: { ideal: 720 },
              facingMode: "user",
            },
            audio: false,
          });

          // 创建隐藏的video元素
          if (!webcamVideo) {
            webcamVideo = document.createElement("video");
            webcamVideo.setAttribute("playsinline", "");
            webcamVideo.style.display = "none";
            document.body.appendChild(webcamVideo);
          }

          webcamVideo.srcObject = webcamStream;
          await webcamVideo.play();

          // 设置canvas尺寸
          canvas.width = webcamVideo.videoWidth;
          canvas.height = webcamVideo.videoHeight;

          // 开始绘制摄像头画面
          isPlaying = true;
          drawWebcamFrame();

          addLog("摄像头已启动", "success");
          updateStatus("ready", "摄像头运行中");

          // 启用控制按钮
          document.getElementById("btnInitialize").disabled = false;
          document.getElementById("btnStop").disabled = false;
        } catch (error) {
          console.error("摄像头访问失�?", error);
          addLog(`摄像头访问失�? ${error.message}`, "error");
          alert(
            "无法访问摄像头。请确保：\n1. 已授予摄像头权限\n2. 摄像头未被其他程序占用\n3. 使用HTTPS或localhost访问"
          );
        }
      }

      function drawWebcamFrame() {
        if (!isPlaying || !webcamVideo || mediaSourceType !== "webcam") return;

        // 绘制当前�?        ctx.drawImage(webcamVideo, 0, 0, canvas.width, canvas.height);

        // 如果已初始化跟踪，调用API
        if (trackingInitialized) {
          processWebcamFrame();
        } else {
          // 未初始化，重绘标�?          points.forEach((p) => drawPoint(p.x, p.y, p.label));
          boxes.forEach((b) => drawBox(b.x1, b.y1, b.x2, b.y2));
        }

        updateFPS();
        requestAnimationFrame(drawWebcamFrame);
      }

      async function processWebcamFrame() {
        try {
          const frameData = canvas.toDataURL("image/png");
          const response = await fetch("/api/v1/video/advanced/track_frame", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              frame_data: frameData,
              frame_idx: currentFrame++,
            }),
          });

          if (response.ok) {
            const result = await response.json();
            if (result.success && result.objects) {
              result.objects.forEach((obj) => {
                drawTrackingBox(obj.box, obj.id, obj.confidence);
              });
              updateTrackedObjects(result.objects);
            }
          }
        } catch (error) {
          console.error("处理摄像头帧失败:", error);
        }
      }

      function showIPCameraConfig() {
        document.getElementById("uploadArea").style.display = "none";
        document.getElementById("ipCameraConfig").style.display = "block";
        stopAllMediaSources();
        addLog("切换到IP摄像头模�?, "info");
      }

      async function connectIPCamera() {
        const url = document.getElementById("ipCameraUrl").value.trim();

        if (!url) {
          alert("请输入IP摄像头地址");
          return;
        }

        mediaSourceType = "ipcamera";
        addLog(`正在连接IP摄像�? ${url}`, "info");

        try {
          // 通过WebSocket连接后端，后端处理RTSP�?          const wsUrl = `ws://${window.location.host}/ws/video`;
          ipCameraWs = new WebSocket(wsUrl);

          ipCameraWs.onopen = () => {
            addLog("WebSocket连接已建�?, "success");
            // 发送IP摄像头地址
            ipCameraWs.send(
              JSON.stringify({
                type: "connect_ip_camera",
                url: url,
              })
            );
          };

          ipCameraWs.onmessage = (event) => {
            const data = JSON.parse(event.data);

            if (data.type === "frame") {
              // 接收到视频帧
              const img = new Image();
              img.onload = () => {
                if (
                  canvas.width !== img.width ||
                  canvas.height !== img.height
                ) {
                  canvas.width = img.width;
                  canvas.height = img.height;
                }
                ctx.drawImage(img, 0, 0);

                // 如果已初始化跟踪，处理帧
                if (trackingInitialized && data.objects) {
                  data.objects.forEach((obj) => {
                    drawTrackingBox(obj.box, obj.id, obj.confidence);
                  });
                  updateTrackedObjects(data.objects);
                }

                updateFPS();
              };
              img.src = "data:image/jpeg;base64," + data.frame;
            } else if (data.type === "error") {
              addLog(`IP摄像头错�? ${data.message}`, "error");
              alert(`连接失败: ${data.message}`);
            }
          };

          ipCameraWs.onerror = (error) => {
            console.error("WebSocket错误:", error);
            addLog("WebSocket连接失败", "error");
            alert(
              "连接IP摄像头失败。请检查：\n1. 摄像头地址是否正确\n2. 网络是否可达\n3. 后端服务是否支持RTSP"
            );
          };

          ipCameraWs.onclose = () => {
            addLog("WebSocket连接已关�?, "warning");
            updateStatus("idle", "连接已断开");
          };

          updateStatus("tracking", "正在连接...");
          document.getElementById("btnInitialize").disabled = false;
          document.getElementById("btnStop").disabled = false;
        } catch (error) {
          console.error("连接IP摄像头失�?", error);
          addLog(`连接失败: ${error.message}`, "error");
          alert("连接失败: " + error.message);
        }
      }

      function stopAllMediaSources() {
        // 停止摄像�?        if (webcamStream) {
          webcamStream.getTracks().forEach((track) => track.stop());
          webcamStream = null;
        }

        if (webcamVideo) {
          webcamVideo.pause();
          webcamVideo.srcObject = null;
        }

        // 停止视频播放
        if (currentVideo) {
          currentVideo.pause();
          currentVideo = null;
        }

        // 关闭WebSocket
        if (ipCameraWs) {
          ipCameraWs.close();
          ipCameraWs = null;
        }

        // 停止播放循环
        if (animationFrameId) {
          cancelAnimationFrame(animationFrameId);
          animationFrameId = null;
        }

        isPlaying = false;
        trackingInitialized = false;
        currentFrame = 0;

        updateStatus("idle", "等待初始�?);
      }

      // 初始化提示文�?      updateInstructions();
    </script>
  </body>
</html>
