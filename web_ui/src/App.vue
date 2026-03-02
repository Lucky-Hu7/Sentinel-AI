<!--
  App.vue - 根组件
  
 保留一个 <router-view>，作为路由的"画框"
  
  什么是 <router-view>？
  =====================
  <router-view> 是 Vue Router 提供的组件，可以理解为一个"画框"。
  根据当前 URL，Vue Router 会自动把对应的页面组件"放进"这个画框中。
  
  例如：
  - URL 是 /       → <router-view> 显示 Login.vue
  - URL 是 /monitor → <router-view> 显示 FaceMonitor.vue
  - URL 是 /admin   → <router-view> 显示 AdminDashboard.vue
  
  就像电视换频道：电视（<router-view>）不变，播放的内容（组件）在变。
-->

<template>
  <!-- 
    整个应用的根元素
    <router-view /> 会被替换为当前路由对应的页面组件
  -->
  <router-view />
</template>

<style>
/* 
  注意：这里没有 scoped！
  因为这是全局样式，需要影响所有子组件。
  重置浏览器默认样式，确保所有页面的基础样式一致。
*/

/* 去除 body 的默认边距 */
body {
  margin: 0;
  padding: 0;
}

/* 确保 #app 容器铺满整个页面 */
#app {
  /* 清除 main.css 中原来可能有的限制性样式 */
  max-width: none;
  margin: 0;
  padding: 0;
}
</style>
