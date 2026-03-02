/**
 * router/index.js - Vue Router 路由配置
 * 
 * 路由就是 URL 和页面的映射关系：
 *   /         → 登录页面
 *   /monitor  → 监控页面（需登录）
 *   /admin    → 管理页面（需登录 + 二次密码验证）
 */

import { createRouter, createWebHistory } from 'vue-router'
import Login from '../views/Login.vue'
import FaceMonitor from '../views/FaceMonitor.vue'
import AdminDashboard from '../views/AdminDashboard.vue'

// =============================================================================
// 路由规则定义
// =============================================================================
const routes = [
  {
    path: '/',
    name: 'Login',
    component: Login,
    meta: { requiresAuth: false }  // 不需要登录
  },
  {
    path: '/monitor',
    name: 'FaceMonitor',
    component: FaceMonitor,
    meta: { requiresAuth: true }   // 需要登录才能访问
  },
  {
    path: '/admin',
    name: 'AdminDashboard',
    component: AdminDashboard,
    meta: { requiresAuth: true }   // 需要登录才能访问
  }
]

// 创建路由实例
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})


// =============================================================================
// 路由守卫 - 每次页面跳转前执行
// =============================================================================
router.beforeEach((to, from, next) => {
  // 从 sessionStorage 读取用户名判断是否已登录
  // 为什么用 sessionStorage？
  // - 关闭浏览器后 sessionStorage 自动清除
  // - 再次打开浏览器时 username 为空，用户需要重新登录
  // - 这比 localStorage 更安全（localStorage 永久保存）
  const username = sessionStorage.getItem('username')
  
  // 需要登录但未登录 → 跳转到登录页
  if (to.meta.requiresAuth && !username) {
    next('/')
    return
  }
  
  // 已登录还访问登录页 → 跳转到监控页
  if (to.path === '/' && username) {
    next('/monitor')
    return
  }
  
  // 通过检查，放行
  next()
})

export default router
