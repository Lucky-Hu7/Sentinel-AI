<!--
  Login.vue - 登录/注册页面
  
  功能：
  1. 登录和注册模式可切换
  2. 登录成功后统一跳转到监控页面
  
  技术点：
  - v-model 双向绑定：输入框的值和变量自动同步
  - @submit.prevent：阻止表单默认提交行为（刷新页面）
  - async/await：处理异步网络请求。
  - axios.post()：发送 JSON 格式的 POST 请求
-->

<script setup>
import { ref } from 'vue'
import axios from 'axios'
import { useRouter } from 'vue-router'

const API_BASE = 'http://localhost:8000'
const router = useRouter()

// =============================================================================
// 响应式状态变量
// =============================================================================
const mode = ref('login')       // 当前模式：'login' 或 'register'
const username = ref('')        // 用户名
const password = ref('')        // 密码
const message = ref('')         // 提示消息
const messageType = ref('')     // 消息类型：'success' 或 'error'
const loading = ref(false)      // 加载状态（防止重复点击）


// 切换登录/注册模式
const toggleMode = () => {
  mode.value = mode.value === 'login' ? 'register' : 'login'
  username.value = ''
  password.value = ''
  message.value = ''
}

// 表单提交
const handleSubmit = async () => {
  if (!username.value.trim() || !password.value.trim()) {
    showMessage('请填写用户名和密码', 'error')
    return
  }
  
  loading.value = true
  message.value = ''
  
  try {
    if (mode.value === 'register') {
      // --- 注册 ---
      await axios.post(`${API_BASE}/register`, {
        username: username.value,
        password: password.value
      })
      showMessage('🎉 注册成功！请切换到登录', 'success')
      setTimeout(() => { mode.value = 'login'; password.value = ''; message.value = '' }, 1500)
    } else {
      // --- 登录 ---
      const response = await axios.post(`${API_BASE}/login`, {
        username: username.value,
        password: password.value
      })
      // 存储用户名到 sessionStorage（路由守卫会检查）
      // 为什么用 sessionStorage？
      // - 关闭浏览器标签页后自动清除，用户需要重新登录
      // - 比 localStorage 更安全（localStorage 永久保存）
      sessionStorage.setItem('username', response.data.username)
      showMessage(`🎉 欢迎回来，${response.data.username}！`, 'success')
      // 统一跳转到监控页面
      setTimeout(() => router.push('/monitor'), 800)
    }
  } catch (error) {
    const detail = error.response?.data?.detail
    showMessage(detail || '网络错误，请检查后端是否启动', 'error')
  } finally {
    loading.value = false
  }
}

const showMessage = (msg, type) => {
  message.value = msg
  messageType.value = type
}
</script>


<template>
  <div class="login-page">
    <div class="login-card">
      
      <!-- 标题 -->
      <div class="card-header">
        <h1>🎭 人脸识别监控系统</h1>
        <p>{{ mode === 'login' ? '欢迎回来，请登录' : '创建新账户' }}</p>
      </div>
      
      <!-- 表单 -->
      <form @submit.prevent="handleSubmit">
        <div class="input-group">
          <label>👤 用户名</label>
          <input v-model="username" type="text" placeholder="请输入用户名" autocomplete="username" />
        </div>
        
        <div class="input-group">
          <label>🔒 密码</label>
          <input v-model="password" type="password" placeholder="请输入密码" autocomplete="current-password" />
        </div>
        
        <button type="submit" class="btn-submit" :disabled="loading">
          {{ loading ? '处理中...' : (mode === 'login' ? '🔑 登 录' : '📝 注 册') }}
        </button>
      </form>
      
      <!-- 提示消息 -->
      <div v-if="message" :class="['tip', messageType]">{{ message }}</div>
      
      <!-- 切换链接 -->
      <div class="toggle-mode">
        <span v-if="mode === 'login'">
          还没有账号？<a href="#" @click.prevent="toggleMode">立即注册</a>
        </span>
        <span v-else>
          已有账号？<a href="#" @click.prevent="toggleMode">返回登录</a>
        </span>
      </div>
    </div>
  </div>
</template>


<style scoped>
.login-page {
  min-height: 100vh;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
}

.login-card {
  background: white;
  border-radius: 20px;
  padding: 40px;
  width: 100%;
  max-width: 420px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
  animation: slideUp 0.5s ease;
}

@keyframes slideUp {
  from { opacity: 0; transform: translateY(30px); }
  to { opacity: 1; transform: translateY(0); }
}

.card-header { text-align: center; margin-bottom: 30px; }
.card-header h1 { font-size: 1.8em; color: #333; margin: 0 0 8px 0; }
.card-header p { color: #888; font-size: 14px; margin: 0; }

.input-group { margin-bottom: 20px; }
.input-group label { display: block; margin-bottom: 8px; font-weight: 600; color: #555; font-size: 14px; }
.input-group input {
  width: 100%; padding: 14px 16px; border: 2px solid #e8e8e8; border-radius: 12px;
  font-size: 15px; box-sizing: border-box; background: #fafafa;
  transition: border-color 0.3s, box-shadow 0.3s;
}
.input-group input:focus {
  outline: none; border-color: #667eea; box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.15); background: white;
}

.btn-submit {
  width: 100%; padding: 15px; background: linear-gradient(135deg, #667eea, #764ba2);
  color: white; border: none; border-radius: 12px; font-size: 16px; font-weight: 600;
  cursor: pointer; transition: all 0.3s; margin-top: 10px; letter-spacing: 2px;
}
.btn-submit:hover:not(:disabled) { transform: translateY(-2px); box-shadow: 0 8px 25px rgba(102, 126, 234, 0.4); }
.btn-submit:disabled { opacity: 0.7; cursor: not-allowed; }

.tip { margin-top: 16px; padding: 12px 16px; border-radius: 10px; font-size: 14px; text-align: center; }
.tip.success { background: #e8f5e9; color: #2e7d32; border: 1px solid #c8e6c9; }
.tip.error { background: #ffebee; color: #c62828; border: 1px solid #ffcdd2; }

.toggle-mode { text-align: center; margin-top: 24px; font-size: 14px; color: #888; }
.toggle-mode a { color: #667eea; text-decoration: none; font-weight: 600; }
.toggle-mode a:hover { text-decoration: underline; }
</style>
