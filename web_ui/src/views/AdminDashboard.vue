<!--
  AdminDashboard.vue - 管理系统页面
  
  功能：
  1. 进入时需要重新输入密码（二次验证）
  2. 统计卡片（已录入人脸数、系统用户数、今日识别数）
  3. 人脸管理（显示姓名+头像，支持删除）
  4. 系统日志（显示识别记录、录入记录等）
  
  要点：
  - onMounted()：组件挂载后自动执行（类似页面加载完成）
  - v-for：循环渲染列表数据
  - await：等待异步请求完成
  - confirm()：浏览器原生确认弹窗
-->

<script setup>
import { ref, onMounted } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'

const API_BASE = 'http://localhost:8000'
const router = useRouter()
const currentUser = sessionStorage.getItem('username') || ''


// =============================================================================
// 响应式状态变量
// =============================================================================

// 密码验证状态
const isVerified = ref(false)      // 是否已通过密码验证
const verifyPassword = ref('')     // 密码输入框
const verifyError = ref('')        // 验证错误消息
const verifying = ref(false)       // 验证中（防止重复点击）

// 统计数据
const stats = ref({ faceCount: 0, userCount: 0, todayCount: 0 })

// 人脸列表
const faces = ref([])

// 管理员用户列表（用于管理系统用户，支持删除）
const users = ref([])

// 日志列表
const logs = ref([])

// 消息提示
const message = ref('')
const messageType = ref('')


// =============================================================================
// 密码二次验证
// =============================================================================
/**
 * 每次进入管理页面都需要重新输入密码
 * 
 * 为什么需要二次验证？
 * 管理页面可以删除人脸数据，操作敏感。
 * 即使用户已登录，也要重新确认身份，防止：
 * - 别人趁你离开时操作
 * - 误操作删除重要数据
 */
const handleVerify = async () => {
  if (!verifyPassword.value.trim()) {
    verifyError.value = '请输入密码'
    return
  }
  
  verifying.value = true
  verifyError.value = ''
  
  //await 会等待后端响应完成后
  try {
    await axios.post(`${API_BASE}/verify_password`, {
      username: currentUser,
      password: verifyPassword.value
    })
    
    // 验证通过，加载数据
    isVerified.value = true // 标记“验证通过”状态
    verifyPassword.value = ''
    loadAllData() // 加载需要权限的数据
    
  } catch (error) {
    verifyError.value = error.response?.data?.detail || '验证失败'
  } finally {
    verifying.value = false
  }
}


// =============================================================================
// 加载所有数据
// =============================================================================
const loadAllData = async () => {
  await Promise.all([loadStats(), loadFaces(), loadLogs(), loadUsers()])
}

// 加载统计数据
const loadStats = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/stats`)
    stats.value = res.data
  } catch (e) {
    console.error('加载统计数据失败:', e)
  }
}

// 加载人脸列表
const loadFaces = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/faces`)
    faces.value = res.data
  } catch (e) {
    console.error('加载人脸列表失败:', e)
  }
}

// 加载日志
const loadLogs = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/logs?limit=50`)
    logs.value = res.data
  } catch (e) {
    console.error('加载日志失败:', e)
  }
}

// 加载系统用户列表（管理员账号）
const loadUsers = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/users`)
    users.value = res.data
  } catch (e) {
    console.error('加载用户列表失败:', e)
  }
}


// =============================================================================
// 删除系统用户（管理员账号）
// =============================================================================
/**
 * 从 sys_users 表中彻底删除一个管理员账号
 * 
 * 注意：
 * - 不能删除自己（防止把自己锁在外面）
 * - 删除后该用户无法再登录系统
 * - 此操作不可恢复
 */
const handleDeleteUser = async (user) => {
  // 不能删除自己
  if (user.username === currentUser) {
    showMessage('❌ 不能删除当前登录的账号！', 'error')
    return
  }
  
  // 弹出确认框
  if (!confirm(`确定要删除管理员 "${user.username}" 吗？\n\n删除后该用户将无法登录系统，此操作不可恢复！`)) {
    return
  }
  
  try {
    await axios.delete(`${API_BASE}/api/users/${user.id}`)
    showMessage(`✓ 已删除管理员 ${user.username}`, 'success')
    // 重新加载数据（刷新列表和统计）
    await loadAllData()
  } catch (error) {
    showMessage(error.response?.data?.detail || '删除失败', 'error')
  }
}


// =============================================================================
// 删除人脸
// =============================================================================
/**
 * 彻底删除一个人脸记录
 * 
 * 删除三个地方的数据：
 * 1. 数据库记录（users 表）
 * 2. 磁盘图片（faces/xxx.jpg）
 * 3. 内存特征（摄像头运行时立即生效）
 */
const handleDeleteFace = async (face) => {
  // confirm() 弹出确认框，用户点"确定"返回 true，点"取消"返回 false
  if (!confirm(`确定要删除 "${face.name}" 的人脸数据吗？\n\n此操作不可恢复！将同时删除：\n• 数据库记录\n• 照片文件`)) {
    return
  }
  
  try {
    // 发送 DELETE 请求
    await axios.delete(`${API_BASE}/api/faces/${face.id}`)
    showMessage(`✓ 已删除 ${face.name}`, 'success')
    
    // 重新加载数据（刷新列表和统计）
    await loadAllData()
    
  } catch (error) {
    showMessage(error.response?.data?.detail || '删除失败', 'error')
  }
}


// =============================================================================
// 返回监控页
// =============================================================================
const goBack = () => {
  router.push('/monitor')
}

// 退出登录
const handleLogout = () => {
  sessionStorage.removeItem('username')
  router.push('/')
}


// =============================================================================
// 工具函数
// =============================================================================

// 获取人脸头像 URL
const getFaceImageUrl = (faceId) => `${API_BASE}/api/face_image/${faceId}`

// 日志类型的中文标签和颜色
const logTypeMap = {
  recognize: { label: '👁️ 识别', color: '#3498db' },
  register_face: { label: '📷 录入', color: '#27ae60' },
  delete_face: { label: '🗑️ 删脸', color: '#e74c3c' },
  delete_user: { label: '🗑️ 删用户', color: '#e67e22' },
  user_login: { label: '🔑 登录', color: '#9b59b6' },
  user_register: { label: '📝 注册', color: '#f39c12' }
}

const getLogLabel = (type) => logTypeMap[type]?.label || type
const getLogColor = (type) => logTypeMap[type]?.color || '#888'

// 消息提示
const showMessage = (msg, type) => {
  message.value = msg
  messageType.value = type
  setTimeout(() => { message.value = '' }, 3000)
}
</script>


<template>
  <div class="admin-page">
    
    <!-- ==================== 密码验证遮罩 ==================== -->
    <!-- 
      v-if="!isVerified"：未通过验证时显示
      这是一个全屏遮罩，覆盖整个页面，强制用户先输入密码
    -->
    <div v-if="!isVerified" class="verify-overlay">
      <div class="verify-card">
        <h2>🔒 请输入密码</h2>
        <p>进入管理系统需要重新验证身份</p>
        <p class="verify-user">当前用户：{{ currentUser }}</p>
        
        <form @submit.prevent="handleVerify">
          <input
            v-model="verifyPassword"
            type="password"
            placeholder="请输入密码"
            class="verify-input"
            autofocus
          />
          <div v-if="verifyError" class="verify-error">{{ verifyError }}</div>
          
          <div class="verify-buttons">
            <button type="submit" class="btn-verify" :disabled="verifying">
              {{ verifying ? '验证中...' : '确认进入' }}
            </button>
            <button type="button" @click="goBack" class="btn-back">返回监控</button>
          </div>
        </form>
      </div>
    </div>

    <!-- ==================== 管理页面主内容 ==================== -->
    <!-- v-else：通过验证后显示 -->
    <template v-else>
      
      <!-- 导航栏 -->
      <nav class="navbar">
        <div class="nav-left">
          <span class="nav-title">⚙️ 管理系统</span>
        </div>
        <div class="nav-right">
          <button @click="goBack" class="nav-link">📹 返回监控</button>
          <button @click="loadAllData" class="nav-link">🔄 刷新数据</button>
          <span class="nav-user">👤 {{ currentUser }}</span>
          <button @click="handleLogout" class="btn-logout">退出登录</button>
        </div>
      </nav>
      
      <div class="content">
        
        <!-- ==================== 统计卡片 ==================== -->
        <div class="stats-grid">
          <div class="stat-card blue">
            <div class="stat-icon">👥</div>
            <div class="stat-info">
              <div class="stat-number">{{ stats.faceCount }}</div>
              <div class="stat-label">已录入人脸</div>
            </div>
          </div>
          <div class="stat-card green">
            <div class="stat-icon">🔑</div>
            <div class="stat-info">
              <div class="stat-number">{{ stats.userCount }}</div>
              <div class="stat-label">系统用户</div>
            </div>
          </div>
          <div class="stat-card purple">
            <div class="stat-icon">📋</div>
            <div class="stat-info">
              <div class="stat-number">{{ stats.todayCount }}</div>
              <div class="stat-label">今日识别</div>
            </div>
          </div>
        </div>
        
        <!-- ==================== 两栏布局 ==================== -->
        <div class="panel-grid">
          
          <!-- 左栏：人脸管理 -->
          <div class="panel">
            <h3>👤 人脸管理</h3>
            <p>管理已录入的人脸数据，删除后将彻底移除。</p>
            
            <!-- 人脸列表 -->
            <div v-if="faces.length === 0" class="empty-state">
              暂无录入的人脸数据
            </div>
            <div v-else class="face-list">
              <!--
                v-for：循环渲染列表
                :key：每项的唯一标识，Vue 用它来高效更新 DOM
              -->
              <div v-for="face in faces" :key="face.id" class="face-item">
                <!-- 头像 -->
                <img
                  :src="getFaceImageUrl(face.id)"
                  :alt="face.name"
                  class="face-avatar"
                  @error="$event.target.src='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2280%22>👤</text></svg>'"
                />
                <!-- 信息 -->
                <div class="face-info">
                  <div class="face-name">{{ face.name }}</div>
                  <div class="face-time">录入时间：{{ face.created_at }}</div>
                </div>
                <!-- 删除按钮 -->
                <button @click="handleDeleteFace(face)" class="btn-delete" title="删除">
                  🗑️
                </button>
              </div>
            </div>
          </div>
          
          <!-- 中栏：用户管理（管理员账号） -->
          <div class="panel">
            <h3>🔑 用户管理</h3>
            <p>管理系统登录账号（sys_users 表），可删除管理员。</p>
            
            <div v-if="users.length === 0" class="empty-state">
              暂无系统用户
            </div>
            <div v-else class="face-list">
              <div v-for="user in users" :key="user.id" class="face-item">
                <!-- 用户图标 -->
                <div class="user-icon">👤</div>
                <!-- 用户信息 -->
                <div class="face-info">
                  <div class="face-name">
                    {{ user.username }}
                    <!-- 当前登录用户显示标记 -->
                    <span v-if="user.username === currentUser" class="current-tag">（当前）</span>
                  </div>
                  <div class="face-time">注册时间：{{ user.created_at }}</div>
                </div>
                <!-- 删除按钮（不能删除自己） -->
                <button 
                  v-if="user.username !== currentUser"
                  @click="handleDeleteUser(user)" 
                  class="btn-delete" 
                  title="删除此管理员">
                  🗑️
                </button>
                <span v-else class="self-tag">本人</span>
              </div>
            </div>
          </div>
          
          <!-- 右栏：系统日志 -->
          <div class="panel">
            <h3>📋 系统日志</h3>
            <p>显示识别记录、录入/删除操作等。</p>
            
            <div v-if="logs.length === 0" class="empty-state">
              暂无日志记录
            </div>
            <div v-else class="log-list">
              <div v-for="(log, index) in logs" :key="index" class="log-item">
                <!-- 日志类型标签 -->
                <span class="log-tag" :style="{ background: getLogColor(log.type) }">
                  {{ getLogLabel(log.type) }}
                </span>
                <!-- 日志内容 -->
                <span class="log-detail">{{ log.detail }}</span>
                <!-- 时间 -->
                <span class="log-time">{{ log.time }}</span>
              </div>
            </div>
          </div>
          
        </div>
      </div>
    </template>
    
    <!-- 消息提示 -->
    <transition name="fade">
      <div v-if="message" :class="['msg-toast', messageType]">{{ message }}</div>
    </transition>
  </div>
</template>


<style scoped>
/* ==================== 页面容器 ==================== */
.admin-page {
  min-height: 100vh;
  background: linear-gradient(135deg, #2c3e50 0%, #3498db 100%);
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
}

/* ==================== 密码验证遮罩 ==================== */
.verify-overlay {
  min-height: 100vh; display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #2c3e50 0%, #3498db 100%);
}
.verify-card {
  background: white; border-radius: 20px; padding: 40px; width: 100%; max-width: 400px;
  box-shadow: 0 20px 60px rgba(0,0,0,0.3); text-align: center;
}
.verify-card h2 { margin: 0 0 8px 0; color: #333; }
.verify-card p { color: #888; font-size: 14px; margin: 0 0 8px 0; }
.verify-user { color: #3498db; font-weight: 600; margin-bottom: 20px !important; }
.verify-input {
  width: 100%; padding: 14px 16px; border: 2px solid #e8e8e8; border-radius: 12px;
  font-size: 15px; box-sizing: border-box; text-align: center; margin-bottom: 12px;
}
.verify-input:focus { outline: none; border-color: #3498db; box-shadow: 0 0 0 3px rgba(52,152,219,0.15); }
.verify-error { color: #e74c3c; font-size: 13px; margin-bottom: 12px; }
.verify-buttons { display: flex; gap: 10px; }
.btn-verify {
  flex: 1; padding: 12px; background: linear-gradient(135deg, #3498db, #2980b9);
  color: white; border: none; border-radius: 10px; font-size: 15px; font-weight: 600;
  cursor: pointer; transition: all 0.3s;
}
.btn-verify:hover:not(:disabled) { transform: translateY(-2px); box-shadow: 0 4px 15px rgba(52,152,219,0.4); }
.btn-verify:disabled { opacity: 0.7; cursor: not-allowed; }
.btn-back {
  flex: 1; padding: 12px; background: #f0f0f0; color: #666; border: none;
  border-radius: 10px; font-size: 15px; cursor: pointer; transition: all 0.3s;
}
.btn-back:hover { background: #e0e0e0; }

/* ==================== 导航栏 ==================== */
.navbar {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px 30px; background: rgba(255,255,255,0.1);
  backdrop-filter: blur(10px); border-bottom: 1px solid rgba(255,255,255,0.1);
}
.nav-title { color: white; font-size: 1.2em; font-weight: 700; }
.nav-right { display: flex; align-items: center; gap: 12px; }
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

/* ==================== 主内容 ==================== */
.content { max-width: 1200px; margin: 0 auto; padding: 25px 20px; }

/* ==================== 统计卡片 ==================== */
.stats-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-bottom: 25px; }
.stat-card {
  background: white; border-radius: 16px; padding: 20px; display: flex;
  align-items: center; gap: 15px; box-shadow: 0 8px 25px rgba(0,0,0,0.15);
  transition: transform 0.3s;
}
.stat-card:hover { transform: translateY(-4px); }
.stat-icon { font-size: 36px; }
.stat-number { font-size: 26px; font-weight: 700; color: #333; }
.stat-label { font-size: 13px; color: #888; margin-top: 2px; }
.stat-card.blue { border-top: 4px solid #3498db; }
.stat-card.green { border-top: 4px solid #27ae60; }
.stat-card.purple { border-top: 4px solid #9b59b6; }

/* ==================== 功能面板 ==================== */
.panel-grid { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 20px; }
.panel {
  background: white; border-radius: 16px; padding: 25px;
  box-shadow: 0 8px 25px rgba(0,0,0,0.15); max-height: 600px; overflow-y: auto;
}
.panel h3 { margin: 0 0 6px 0; color: #333; font-size: 1.1em; }
.panel p { margin: 0 0 15px 0; color: #888; font-size: 13px; }

.empty-state {
  padding: 40px; text-align: center; background: #f8f9fa; border-radius: 10px;
  color: #aaa; font-size: 14px;
}

/* ==================== 人脸列表 ==================== */
.face-list { display: flex; flex-direction: column; gap: 10px; }
.face-item {
  display: flex; align-items: center; gap: 12px; padding: 12px;
  border-radius: 10px; background: #f8f9fa; transition: background 0.2s;
}
.face-item:hover { background: #eef2ff; }
.face-avatar {
  width: 50px; height: 50px; border-radius: 50%; object-fit: cover;
  border: 2px solid #ddd; flex-shrink: 0;
}
.face-info { flex: 1; min-width: 0; }
.face-name { font-weight: 600; color: #333; font-size: 15px; }
.face-time { font-size: 12px; color: #999; margin-top: 2px; }
.btn-delete {
  padding: 6px 10px; border: none; border-radius: 8px; background: #fee;
  cursor: pointer; font-size: 16px; transition: all 0.2s; flex-shrink: 0;
}
.btn-delete:hover { background: #fcc; transform: scale(1.1); }

/* ==================== 用户管理样式 ==================== */
.user-icon {
  width: 50px; height: 50px; border-radius: 50%; background: #e8f4fd;
  display: flex; align-items: center; justify-content: center; font-size: 24px;
  flex-shrink: 0; border: 2px solid #b3d9f2;
}
.current-tag {
  font-size: 11px; color: #3498db; font-weight: normal; margin-left: 4px;
}
.self-tag {
  padding: 4px 10px; border-radius: 8px; background: #e8f5e9;
  color: #27ae60; font-size: 12px; font-weight: 600; flex-shrink: 0;
}

/* ==================== 日志列表 ==================== */
.log-list { display: flex; flex-direction: column; gap: 6px; }
.log-item {
  display: grid;
  grid-template-columns: 1fr auto;
  grid-template-areas:
    "tag time"
    "detail detail";
  row-gap: 4px;
  column-gap: 10px;
  padding: 8px 12px;
  border-radius: 8px;
  background: #f8f9fa;
  font-size: 13px;
}
.log-tag {
  padding: 2px 8px; border-radius: 4px; color: white; font-size: 11px;
  white-space: nowrap; flex-shrink: 0;
}
.log-tag { grid-area: tag; justify-self: start; align-self: start; }
.log-time { grid-area: time; justify-self: end; align-self: start; color: #999; font-size: 11px; white-space: nowrap; }
.log-detail {
  grid-area: detail;
  color: #333;
  white-space: normal;
  overflow-wrap: anywhere;
  line-height: 1.35;
}

/* ==================== 消息提示 ==================== */
.msg-toast {
  position: fixed; top: 20px; left: 50%; transform: translateX(-50%);
  padding: 12px 25px; border-radius: 10px; color: white; font-weight: 500;
  box-shadow: 0 5px 20px rgba(0,0,0,0.3); z-index: 1000;
}
.msg-toast.success { background: linear-gradient(135deg, #27ae60, #229954); }
.msg-toast.error { background: linear-gradient(135deg, #e74c3c, #c0392b); }
.fade-enter-active, .fade-leave-active { transition: opacity 0.3s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }

/* ==================== 响应式 ==================== */
@media (max-width: 1024px) {
  .panel-grid { grid-template-columns: 1fr; }
}
@media (max-width: 768px) {
  .stats-grid { grid-template-columns: 1fr; }
  .navbar { flex-direction: column; gap: 10px; }
}
</style>
