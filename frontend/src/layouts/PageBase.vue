<template>
  <div class="d-flex min-vh-100">
    <aside class="sidebar bg-primary p-3 d-flex flex-column flex-shrink-0">
      <nav class="nav nav-pills flex-column gap-1" aria-label="主导航">
        <RouterLink class="nav-link sidebar-link" to="/home">
          <i class="bi bi-house-door-fill" aria-hidden="true"></i>
          <span>首页</span>
        </RouterLink>

        <div class="small text-center text-white-50 mt-3 mb-1">文档解析</div>
        <RouterLink class="nav-link sidebar-link" to="/parsediong">
          <i class="bi bi-file-earmark-arrow-up-fill" aria-hidden="true"></i>
          <span>进行中（文档解析）</span>
        </RouterLink>
        <RouterLink class="nav-link sidebar-link" to="/parsedone">
          <i class="bi bi-file-earmark-check-fill" aria-hidden="true"></i>
          <span>已完成（文档解析）</span>
        </RouterLink>

        <div class="small text-center text-white-50 mt-4 mb-1">文档翻译（待完工）</div>
        <span class="nav-link sidebar-link disabled" aria-disabled="true">
          <i class="bi bi-translate" aria-hidden="true"></i>
          <span>进行中（文档翻译）</span>
        </span>
        <span class="nav-link sidebar-link disabled" aria-disabled="true">
          <i class="bi bi-file-earmark-text-fill" aria-hidden="true"></i>
          <span>已完成（文档翻译）</span>
        </span>
      </nav>
    </aside>

    <main class="flex-grow-1">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.sidebar {
  width: 280px;
}

.sidebar-link {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  color: var(--bs-white);
  white-space: nowrap;
}

.sidebar-link:hover,
.sidebar-link.router-link-active {
  color: var(--bs-primary);
  background-color: var(--bs-white);
}

.sidebar-link.disabled {
  color: rgba(255, 255, 255, 0.45);
  background-color: transparent;
  pointer-events: none;
}

.sidebar-link .bi {
  width: 1.25rem;
  text-align: center;
}

@media (max-width: 575.98px) {
  .sidebar {
    width: 240px;
  }
}
</style>
