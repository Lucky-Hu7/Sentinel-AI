/**
 * main.js - Vue 应用的入口文件
 * 
 * 这个文件负责：
 * 1. 创建 Vue 应用实例
 * 2. 注册插件（如 Vue Router）
 * 3. 挂载到 HTML 的 #app 元素上
 * 
 * 执行顺序：
 * index.html 加载 → main.js 执行 → 创建 Vue 应用 → 挂载到 DOM
 */

import { createApp } from 'vue'
import App from './App.vue'

// 引入 Vue Router 路由配置
// 这个文件定义了 URL 和页面组件的映射关系
import router from './router'

// 引入全局 CSS 样式
import './assets/main.css'

// 创建 Vue 应用
const app = createApp(App)

// 注册 Vue Router 插件
// .use(router) 让整个应用拥有路由功能
// 之后在任何组件中都可以使用 <router-view>, <router-link>, useRouter() 等
app.use(router)

// 挂载应用到 HTML 中 id="app" 的元素上
// 从此，Vue 开始接管这个 DOM 元素
app.mount('#app')
