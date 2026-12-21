import { createRouter, createWebHashHistory } from 'vue-router'
import HomeView from './views/HomeView.vue'

// Hash routing so deep links work on GitHub Pages and from the runner without server rewrites.
export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    {
      path: '/agents/:where(computer|cloud)/:id',
      name: 'agent',
      component: () => import('./views/AgentView.vue'),
      props: true,
    },
    { path: '/settings', name: 'settings', component: () => import('./views/SettingsView.vue') },
    { path: '/pair', name: 'pair', component: () => import('./views/PairView.vue') },
    { path: '/:pathMatch(.*)*', redirect: { name: 'home' } },
  ],
  scrollBehavior(to) {
    return to.hash ? { el: to.hash, top: 72 } : { top: 0 }
  },
})
