<!--
  FaceMonitor.vue - 人脸识别监控页面（主页面）
  
  功能：
  - 左侧：识别结果面板（轮询后端 /api/recognized）
  - 中间：实时视频监控（开始/停止）
  - 右侧：人脸录入（拍照/上传）
  - 导航栏：右上角有"管理系统"入口和退出按钮
  
  架构说明：
  - 视频画面上只显示人脸方框（绿色=已识别，红色=未知），不显示名字
  - 识别结果（人名）在左侧的独立面板中展示
  - 前端每 1.5 秒轮询 /api/recognized 接口获取最新识别结果
  - 这种设计让视频渲染更轻量，画面更流畅
-->

<script setup>
import { ref, onBeforeUnmount, onMounted } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'

const API_BASE = 'http://localhost:8000'
const router = useRouter()

// 从 sessionStorage 读取当前登录用户
// sessionStorage 在关闭浏览器标签页后自动清除（需重新登录）
const currentUser = sessionStorage.getItem('username') || '未知用户'

// =============================================================================
// 响应式状态变量
// =============================================================================
const isMonitoring = ref(false)      // 是否正在监控
const currentVideoUrl = ref('')      // 视频流地址
const name = ref('')                 // 录入姓名
const fileInput = ref(null)          // 文件输入框引用
const message = ref('')              // 提示消息
const messageType = ref('')          // 消息类型（success / error）

// --- 防重复点击状态 ---
const isCapturing = ref(false)       // 是否正在拍照录入中
const isUploading = ref(false)       // 是否正在上传录入中

// --- 识别结果（侧边面板用） ---
const recognizedFaces = ref([])      // 当前识别到的人脸列表
let recognitionTimer = null          // 轮询定时器引用


// =============================================================================
// 识别结果轮询（供侧边面板展示）
// =============================================================================

/**
 * 启动识别结果轮询
 * 每 1.5 秒从后端获取最新的识别结果，更新侧边面板
 */
const startRecognitionPolling = () => {
  // 先立即获取一次
  fetchRecognitionResults()
  // 然后每 1.5 秒获取一次
  recognitionTimer = setInterval(fetchRecognitionResults, 1500)
}

/**
 * 停止识别结果轮询
 * 在停止监控或离开页面时调用
 */
const stopRecognitionPolling = () => {
  if (recognitionTimer) {
    clearInterval(recognitionTimer)
    recognitionTimer = null
  }
  recognizedFaces.value = []
}

/**
 * 从后端获取当前的识别结果
 * 静默处理错误（不弹提示），因为这是后台轮询
 */
const fetchRecognitionResults = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/recognized`)
    recognizedFaces.value = res.data.results || []
  } catch (e) {
    // 轮询失败时静默忽略，不影响用户体验
  }
}


// =============================================================================
// 退出登录
// =============================================================================
const handleLogout = async () => {
  // 如果正在监控，先停止摄像头和轮询
  if (isMonitoring.value) {
    stopRecognitionPolling()
    try { await axios.get(`${API_BASE}/stop_video`) } catch (e) { /* 忽略 */ }
    isMonitoring.value = false
    currentVideoUrl.value = ''
  }
  // 清除登录信息并跳转到登录页
  sessionStorage.removeItem('username')
  router.push('/')
}


// =============================================================================
// 进入管理系统
// =============================================================================
const goToAdmin = () => {
  router.push('/admin')
}


// =============================================================================
// 监控开关
// =============================================================================
const toggleMonitor = async () => {
  if (isMonitoring.value) {
    // ── 停止监控 ──
    stopRecognitionPolling()
    isMonitoring.value = false
    currentVideoUrl.value = ''
    try { await axios.get(`${API_BASE}/stop_video`) } catch (e) { console.error(e) }
  } else {
    // ── 开始监控 ──
    // 加时间戳防止浏览器缓存旧的视频流
    currentVideoUrl.value = `${API_BASE}/video_feed?t=${Date.now()}`
    isMonitoring.value = true
    // 启动识别结果轮询（供侧边面板展示）
    startRecognitionPolling()
  }
}


// =============================================================================
// 拍照录入
// =============================================================================
const handleCapture = async () => {
  if (!name.value.trim()) { showMessage('请输入姓名', 'error'); return }
  if (!isMonitoring.value) { showMessage('请先开启监控再拍照', 'error'); return }

  // 防止重复点击
  if (isCapturing.value) return
  isCapturing.value = true

  try {
    const response = await axios.post(
      `${API_BASE}/register_camera`,
      { name: name.value },
      { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }
    )
    if (response.data.success) {
      showMessage(response.data.message, 'success')
      name.value = ''
    } else {
      showMessage(response.data.message, 'error')
    }
  } catch (error) {
    showMessage('网络错误: ' + error.message, 'error')
  } finally {
    isCapturing.value = false
  }
}


// =============================================================================
// 上传照片录入
// =============================================================================
const handleUpload = () => {
  if (!name.value.trim()) { showMessage('请输入姓名', 'error'); return }
  if (isUploading.value) return
  fileInput.value.click()
}

const onFileSelected = async (event) => {
  const file = event.target.files[0]
  if (!file) return

  const validTypes = ['image/jpeg', 'image/png', 'image/jpg']
  if (!validTypes.includes(file.type)) {
    showMessage('请选择 JPG 或 PNG 格式的图片', 'error')
    return
  }

  isUploading.value = true

  try {
    const formData = new FormData()
    formData.append('name', name.value)
    formData.append('file', file)

    const response = await axios.post(`${API_BASE}/register_upload`, formData)
    if (response.data.success) {
      showMessage(response.data.message, 'success')
      name.value = ''
    } else {
      showMessage(response.data.message, 'error')
    }
  } catch (error) {
    showMessage('上传失败: ' + error.message, 'error')
  } finally {
    event.target.value = ''
    isUploading.value = false
  }
}

// 显示消息（3秒后自动消失）
const showMessage = (msg, type) => {
  message.value = msg
  messageType.value = type
  setTimeout(() => { message.value = '' }, 3000)
}


// =============================================================================
// 页面离开时自动关闭摄像头和停止轮询
// =============================================================================

const stopCamera = () => {
  if (isMonitoring.value) {
    // 使用 sendBeacon 确保页面关闭时请求能发送成功
    navigator.sendBeacon(`${API_BASE}/stop_video`)
    isMonitoring.value = false
    currentVideoUrl.value = ''
  }
}

// Vue 组件销毁前（路由跳转时触发）
onBeforeUnmount(() => {
  stopRecognitionPolling()
  stopCamera()
  window.removeEventListener('beforeunload', handleBeforeUnload)
})

// 浏览器关闭/刷新事件
const handleBeforeUnload = () => {
  stopRecognitionPolling()
  stopCamera()
}

// 组件挂载时注册事件监听
onMounted(() => {
  window.addEventListener('beforeunload', handleBeforeUnload)
})
</script>


<template>
  <div class="monitor-page">

    <!-- ==================== 导航栏 ==================== -->
    <nav class="navbar">
      <div class="nav-left">
        <span class="nav-title">🎭 人脸识别监控系统</span>
      </div>
      <div class="nav-right">
        <button @click="goToAdmin" class="nav-link">⚙️ 管理系统</button>
        <span class="nav-user">👤 {{ currentUser }}</span>
        <button @click="handleLogout" class="btn-logout">退出登录</button>
      </div>
    </nav>

    <!-- ==================== 主内容区（三列布局） ==================== -->
    <div class="main-content">

      <!-- ========== 左侧：识别结果面板 ========== -->
      <div class="recognition-section">
        <div class="section-header"><h2>🎯 识别结果</h2></div>

        <div class="recognition-panel">
          <!-- 未开启监控时的提示 -->
          <div v-if="!isMonitoring" class="panel-placeholder">
            <div class="panel-placeholder-icon">🔍</div>
            <div>开启监控后显示识别结果</div>
          </div>

          <!-- 监控中但未识别到人脸 -->
          <div v-else-if="recognizedFaces.length === 0" class="panel-placeholder">
            <div class="panel-placeholder-icon">👀</div>
            <div>暂未识别到人脸</div>
            <div class="panel-hint">请面向摄像头</div>
          </div>

          <!-- 识别结果列表 -->
          <div v-else class="result-list">
            <div
              v-for="(face, index) in recognizedFaces"
              :key="index"
              :class="['result-item', face.name === 'Unknown' ? 'unknown' : 'known']"
            >
              <div class="result-icon">
                {{ face.name === 'Unknown' ? '❓' : '✅' }}
              </div>
              <div class="result-info">
                <div class="result-name">
                  {{ face.name === 'Unknown' ? '未知人员' : face.name }}
                </div>
                <div class="result-time">{{ face.time }}</div>
              </div>
              <div :class="['result-badge', face.name === 'Unknown' ? 'badge-unknown' : 'badge-known']">
                {{ face.name === 'Unknown' ? '陌生' : '已知' }}
              </div>
            </div>
          </div>
        </div>

        <!-- 图例说明 -->
        <div class="legend-box">
          <h4>📋 方框颜色说明</h4>
          <div class="legend-item">
            <span class="legend-color green"></span>
            <span>绿色框 = 已录入的人员</span>
          </div>
          <div class="legend-item">
            <span class="legend-color red"></span>
            <span>红色框 = 未知人员</span>
          </div>
        </div>
      </div>

      <!-- ========== 中间：视频监控 ========== -->
      <div class="video-section">
        <div class="section-header"><h2>📹 实时监控</h2></div>

        <div class="video-box">
          <img v-if="isMonitoring" :src="currentVideoUrl" alt="监控画面" />
          <div v-else class="placeholder">
            <div class="placeholder-icon">📹</div>
            <div>点击下方按钮开启监控</div>
          </div>
        </div>

        <div class="video-controls">
          <button @click="toggleMonitor" :class="['btn-monitor', { active: isMonitoring }]">
            {{ isMonitoring ? '🛑 停止监控' : '▶️ 开始监控' }}
          </button>
        </div>
      </div>

      <!-- ========== 右侧：人脸录入 ========== -->
      <div class="register-section">
        <div class="section-header"><h2>👤 人脸录入</h2></div>

        <div class="input-group">
          <label>姓名</label>
          <input v-model="name" type="text" placeholder="请输入姓名" @keyup.enter="handleCapture" />
        </div>

        <div class="button-group">
          <div class="button-item">
            <button @click="handleCapture" class="btn-capture"
              :disabled="!isMonitoring || isCapturing"
              :title="!isMonitoring ? '请先开启监控' : isCapturing ? '录入中...' : '点击拍照'">
              {{ isCapturing ? '⏳ 录入中...' : '📷 拍照录入' }}
            </button>
            <p class="hint">使用当前画面</p>
            <p v-if="!isMonitoring" class="warning">⚠️ 需先开启监控</p>
          </div>

          <div class="button-item">
            <button @click="handleUpload" class="btn-upload" :disabled="isUploading">
              {{ isUploading ? '⏳ 上传中...' : '📤 上传照片' }}
            </button>
            <p class="hint">从本地选择</p>
          </div>
        </div>

        <div class="info-box">
          <h4>💡 使用说明</h4>
          <ul>
            <li>照片将保存至 <code>faces/</code> 文件夹</li>
            <li>系统会自动检测重复人脸</li>
            <li>确保照片中人脸清晰可见</li>
            <li>识别结果在左侧面板显示</li>
          </ul>
        </div>

        <!-- 隐藏的文件选择框 -->
        <input type="file" ref="fileInput" @change="onFileSelected" accept="image/jpeg,image/png" style="display: none;" />
      </div>
    </div>

    <!-- 消息提示（顶部居中浮动） -->
    <transition name="fade">
      <div v-if="message" :class="['message', messageType]">{{ message }}</div>
    </transition>
  </div>
</template>


<style scoped>
.monitor-page {
  min-height: 100vh;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
}

/* ==================== 导航栏 ==================== */
.navbar {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 30px; background: rgba(255,255,255,0.12);
  backdrop-filter: blur(10px); border-bottom: 1px solid rgba(255,255,255,0.15);
}
.nav-title { color: white; font-size: 1.2em; font-weight: 700; }
.nav-right { display: flex; align-items: center; gap: 15px; }
.nav-link {
  color: white; padding: 6px 14px; border-radius: 8px; background: rgba(255,255,255,0.15);
  font-size: 13px; cursor: pointer; border: none; transition: all 0.3s;
}
.nav-link:hover { background: rgba(255,255,255,0.25); }
.nav-user { color: white; font-size: 14px; }
.btn-logout {
  padding: 6px 16px; background: rgba(231,76,60,0.8); color: white;
  border: none; border-radius: 8px; cursor: pointer; font-size: 13px; transition: all 0.3s;
}
.btn-logout:hover { background: rgba(231,76,60,1); }

/* ==================== 主内容（三列布局） ==================== */
.main-content {
  display: flex; gap: 20px; max-width: 1400px; margin: 0 auto;
  align-items: flex-start; padding: 20px 15px;
}

/* ==================== 左侧：视频区 ==================== */
.video-section {
  flex: 2; background: white; border-radius: 16px; padding: 20px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.2);
}
.section-header h2 { margin: 0 0 15px 0; color: #333; font-size: 1.3em; }
.video-box {
  width: 100%; aspect-ratio: 4/3; background: #1a1a1a; border-radius: 12px;
  overflow: hidden; display: flex; align-items: center; justify-content: center;
}
.video-box img { width: 100%; height: 100%; object-fit: cover; }
.placeholder { color: #888; text-align: center; }
.placeholder-icon { font-size: 50px; margin-bottom: 10px; }
.video-controls { margin-top: 15px; text-align: center; }
.btn-monitor {
  padding: 12px 35px; font-size: 16px; background: linear-gradient(135deg, #42b983, #36a372);
  color: white; border: none; border-radius: 30px; cursor: pointer; transition: all 0.3s;
  box-shadow: 0 4px 15px rgba(66,185,131,0.4);
}
.btn-monitor:hover { transform: translateY(-2px); }
.btn-monitor.active {
  background: linear-gradient(135deg, #e74c3c, #c0392b);
  box-shadow: 0 4px 15px rgba(231,76,60,0.4);
}

/* ==================== 左侧：识别结果面板 ==================== */
.recognition-section {
  flex: 0.8; background: white; border-radius: 16px; padding: 20px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.2); min-width: 220px;
}

.recognition-panel {
  min-height: 200px;
  background: #f8f9fa;
  border-radius: 12px;
  padding: 15px;
}

/* 面板占位提示 */
.panel-placeholder {
  text-align: center; color: #999; padding: 30px 10px;
}
.panel-placeholder-icon { font-size: 40px; margin-bottom: 10px; }
.panel-hint { font-size: 12px; color: #bbb; margin-top: 6px; }

/* 识别结果列表 */
.result-list {
  display: flex; flex-direction: column; gap: 10px;
}

.result-item {
  display: flex; align-items: center; gap: 10px;
  padding: 12px; border-radius: 10px;
  transition: all 0.3s;
}
.result-item.known {
  background: linear-gradient(135deg, rgba(46, 204, 113, 0.1), rgba(39, 174, 96, 0.1));
  border: 1px solid rgba(46, 204, 113, 0.3);
}
.result-item.unknown {
  background: linear-gradient(135deg, rgba(231, 76, 60, 0.1), rgba(192, 57, 43, 0.1));
  border: 1px solid rgba(231, 76, 60, 0.3);
}

.result-icon { font-size: 24px; flex-shrink: 0; }
.result-info { flex: 1; min-width: 0; }
.result-name {
  font-weight: 600; font-size: 15px; color: #333;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.result-time { font-size: 12px; color: #999; margin-top: 2px; }

.result-badge {
  font-size: 11px; padding: 3px 8px; border-radius: 12px;
  font-weight: 600; flex-shrink: 0;
}
.badge-known { background: rgba(46, 204, 113, 0.2); color: #27ae60; }
.badge-unknown { background: rgba(231, 76, 60, 0.2); color: #e74c3c; }

/* 图例说明 */
.legend-box {
  margin-top: 15px; padding: 12px; background: #f0f2f5; border-radius: 10px;
  border-left: 4px solid #667eea;
}
.legend-box h4 { margin: 0 0 8px 0; color: #333; font-size: 13px; }
.legend-item {
  display: flex; align-items: center; gap: 8px;
  font-size: 12px; color: #666; margin-bottom: 4px;
}
.legend-color {
  width: 16px; height: 16px; border-radius: 4px; flex-shrink: 0;
  border: 2px solid;
}
.legend-color.green { border-color: #2ecc71; background: rgba(46, 204, 113, 0.15); }
.legend-color.red { border-color: #e74c3c; background: rgba(231, 76, 60, 0.15); }

/* ==================== 右侧：录入区 ==================== */
.register-section {
  flex: 1; background: white; border-radius: 16px; padding: 20px;
  box-shadow: 0 10px 30px rgba(0,0,0,0.2); min-width: 250px;
}
.input-group { margin-bottom: 20px; }
.input-group label { display: block; margin-bottom: 8px; font-weight: 600; color: #333; }
.input-group input {
  width: 100%; padding: 12px 15px; border: 2px solid #e0e0e0; border-radius: 10px;
  font-size: 15px; box-sizing: border-box; transition: border-color 0.3s;
}
.input-group input:focus { outline: none; border-color: #667eea; }
.button-group { display: flex; flex-direction: column; gap: 15px; }
.button-item { text-align: center; }
.btn-capture, .btn-upload {
  width: 100%; padding: 14px; font-size: 15px; border: none; border-radius: 10px;
  cursor: pointer; transition: all 0.3s; font-weight: 600;
}
.btn-capture {
  background: linear-gradient(135deg, #3498db, #2980b9); color: white;
  box-shadow: 0 4px 12px rgba(52,152,219,0.3);
}
.btn-capture:hover:not(:disabled) { transform: translateY(-2px); }
.btn-capture:disabled { background: #ccc; cursor: not-allowed; box-shadow: none; }
.btn-upload {
  background: linear-gradient(135deg, #9b59b6, #8e44ad); color: white;
  box-shadow: 0 4px 12px rgba(155,89,182,0.3);
}
.btn-upload:hover:not(:disabled) { transform: translateY(-2px); }
.btn-upload:disabled { background: #ccc; cursor: not-allowed; box-shadow: none; }
.hint { margin: 6px 0 0 0; font-size: 12px; color: #888; }
.warning { margin: 4px 0 0 0; font-size: 12px; color: #e74c3c; }
.info-box {
  margin-top: 25px; padding: 15px; background: #f8f9fa; border-radius: 10px;
  border-left: 4px solid #667eea;
}
.info-box h4 { margin: 0 0 10px 0; color: #333; font-size: 14px; }
.info-box ul { margin: 0; padding-left: 20px; font-size: 13px; color: #666; line-height: 1.8; }
.info-box code { background: #e9ecef; padding: 2px 6px; border-radius: 4px; font-size: 12px; }

/* ==================== 消息提示 ==================== */
.message {
  position: fixed; top: 20px; left: 50%; transform: translateX(-50%);
  padding: 15px 30px; border-radius: 10px; color: white; font-weight: 500;
  box-shadow: 0 5px 20px rgba(0,0,0,0.3); z-index: 1000;
}
.message.success { background: linear-gradient(135deg, #27ae60, #229954); }
.message.error { background: linear-gradient(135deg, #e74c3c, #c0392b); }
.fade-enter-active, .fade-leave-active { transition: opacity 0.3s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

/* ==================== 响应式适配 ==================== */
@media (max-width: 1100px) {
  .main-content { flex-wrap: wrap; }
  .video-section { flex: 1 1 100%; }
  .recognition-section { flex: 1 1 45%; }
  .register-section { flex: 1 1 45%; }
}

@media (max-width: 700px) {
  .main-content { flex-direction: column; }
  .video-section, .recognition-section, .register-section { flex: none; width: 100%; }
  .navbar { flex-direction: column; gap: 10px; }
}
</style>
