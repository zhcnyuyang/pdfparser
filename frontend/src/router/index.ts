import { createRouter, createWebHistory } from 'vue-router'
import PageBase from '../layouts/PageBase.vue'
import Homepage from '../views/Homepage.vue'
import ParseDoing from '../views/ParseDoing.vue'
import ParseDone from '../views/ParseDone.vue'
import Settings from '../views/Settings.vue'
import About from '../views/About.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: PageBase,
      children: [
        {
          path: '',
          name: 'home',
          component: Homepage,
        },
        {
          path: 'home',
          name: 'home-alias',
          component: Homepage,
        },
        {
          path: 'parsediong',
          name: 'parse-doing',
          component: ParseDoing,
        },
        {
          path: 'parsedoing',
          redirect: '/parsediong',
        },
        {
          path: 'parsedone',
          name: 'parse-done',
          component: ParseDone,
        },
        {
          path: 'settings',
          name: 'settings',
          component: Settings,
        },
        {
          path: 'about',
          name: 'about',
          component: About,
        }
      ],
    },
  ],
})

export default router
