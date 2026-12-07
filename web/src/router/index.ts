import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: () => import('../layouts/MainLayout.vue'),
      children: [
        { path: '', name: 'dashboard', component: () => import('../views/Dashboard.vue') },
        { path: 'conversations', name: 'conversations', component: () => import('../views/Conversations.vue') },
        { path: 'items', name: 'items', component: () => import('../views/Items.vue') },
        { path: 'analytics', name: 'analytics', component: () => import('../views/Analytics.vue') },
        { path: 'config', name: 'config', component: () => import('../views/Config.vue') },
        { path: 'logs', name: 'logs', component: () => import('../views/Logs.vue') },
      ],
    },
  ],
})

export default router
