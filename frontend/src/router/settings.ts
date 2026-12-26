import Settings from '../views/Settings.vue'
import SettingsModel from '../views/SettingsModel.vue'

export const settingsRoute = {
  path: '/settings',
  name: 'settings',
  component: Settings,
  children: [
    { path: 'settingsmodel', name: 'settings-model', component: SettingsModel },
  ],
}
