import { createRouter, createWebHistory } from 'vue-router'
import PageBase from '../layouts/PageBase.vue'
import Homepage from '../views/Homepage.vue'
import ParseDoing from '../views/ParseDoing.vue'
import ParseDone from '../views/ParseDone.vue'
import Settings from '../views/Settings.vue'
import SettingsModel from '../views/SettingsModel.vue'
import About from '../views/About.vue'
import TranslateDoing from "../views/TranslateDoing.vue";
import TranslateDone from "../views/TranslateDone.vue";


const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: PageBase,
      children: [
        {
          path: '',
          alias: '/home',
          name: 'home',
          component: Homepage,
        },
        {
          path: 'parsedoing',
          alias: '/parsediong',
          name: 'parse-doing',
          component: ParseDoing,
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
          children:[
              {
                  path: 'settingsmodel',
                  name: 'settings-model',
                  component: SettingsModel
              }
          ]
        },
        {
          path: 'about',
          name: 'about',
          component: About,
        },
        {
          path: 'translatedoing',
            name: 'translate-doing',
            component: TranslateDoing,
        },
        {
          path: 'translatedone',
          name: 'translate-done',
          component: TranslateDone,
        }
      ],
    },
  ],
})

export default router
