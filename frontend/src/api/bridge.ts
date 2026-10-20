export function getBridge() {
    const bridge = window.pywebview?.api
    if (!bridge) throw new Error('请在 PDF Parser 桌面程序中使用此功能。')
    return bridge
}
