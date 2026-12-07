<template>
  <div>
    <el-card>
      <template #header>
        <div class="card-header">
          <span class="card-title">商品管理</span>
          <div class="card-actions">
            <el-button @click="handleSync" :loading="syncing">
              <el-icon><Refresh /></el-icon>
              <span>同步数据</span>
            </el-button>
            <el-popconfirm title="确认擦亮所有商品？" @confirm="handleBumpAll">
              <template #reference>
                <el-button type="primary" :loading="bumping">
                  <el-icon><Promotion /></el-icon>
                  <span>一键擦亮</span>
                </el-button>
              </template>
            </el-popconfirm>
          </div>
        </div>
      </template>

      <el-table :data="healthItems" stripe v-loading="loading">
        <el-table-column type="index" width="50" label="#" />
        <el-table-column prop="title" label="标题" min-width="220" show-overflow-tooltip />
        <el-table-column prop="browse_cnt" label="浏览" width="90" sortable />
        <el-table-column prop="want_cnt" label="想要" width="90" sortable />
        <el-table-column prop="days" label="天数" width="80" sortable />
        <el-table-column prop="daily_browse" label="日均浏览" width="100" sortable />
        <el-table-column label="健康度" width="100">
          <template #default="{ row }">
            <el-tag :type="healthType(row.health)" size="small" effect="light">
              {{ healthLabel(row.health) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button
              size="small"
              type="primary"
              plain
              @click="handleBump(row.item_id)"
              :loading="bumpingIds.has(row.item_id)"
            >
              擦亮
            </el-button>
            <el-button
              size="small"
              type="warning"
              plain
              @click="openSuggestions(row)"
              :loading="suggestingIds.has(row.item_id)"
            >
              优化建议
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- Suggestions Drawer -->
    <el-drawer
      v-model="drawerVisible"
      :title="drawerTitle"
      size="480px"
      direction="rtl"
    >
      <div v-loading="suggestionLoading">
        <template v-if="suggestionError">
          <el-alert :title="suggestionError" type="error" show-icon :closable="false" />
        </template>
        <template v-else-if="suggestionData">
          <!-- Metrics Bar -->
          <div class="metrics-bar">
            <div class="metric-item">
              <div class="metric-value">{{ suggestionData.metrics.daily_browse }}</div>
              <div class="metric-label">日均浏览</div>
            </div>
            <div class="metric-item">
              <div class="metric-value">{{ suggestionData.metrics.browse_cnt }}</div>
              <div class="metric-label">总浏览</div>
            </div>
            <div class="metric-item">
              <div class="metric-value">{{ suggestionData.metrics.want_cnt }}</div>
              <div class="metric-label">想要数</div>
            </div>
            <div class="metric-item">
              <div class="metric-value">{{ suggestionData.metrics.days }}</div>
              <div class="metric-label">上架天数</div>
            </div>
          </div>

          <!-- Summary -->
          <el-alert
            :title="suggestionData.suggestions.summary"
            type="info"
            show-icon
            :closable="false"
            class="summary-alert"
          />

          <!-- Suggestion Cards -->
          <div class="suggestion-cards">
            <el-card
              v-for="item in suggestionFields"
              :key="item.key"
              shadow="hover"
              class="suggestion-card"
            >
              <div class="card-icon">{{ item.icon }}</div>
              <div class="card-body">
                <div class="card-label">{{ item.label }}</div>
                <div class="card-text">{{ suggestionData.suggestions[item.key] }}</div>
              </div>
            </el-card>
          </div>

          <!-- Cache Status -->
          <div class="cache-footer">
            <span class="cache-info">
              {{ suggestionData.cached ? '缓存命中' : '刚刚生成' }}
              · {{ suggestionData.generated_at }}
            </span>
            <el-button size="small" @click="refreshSuggestions" :loading="suggestionLoading">
              重新分析
            </el-button>
          </div>
        </template>
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const healthItems = ref<any[]>([])
const loading = ref(false)
const syncing = ref(false)
const bumping = ref(false)
const bumpingIds = ref<Set<string>>(new Set())
const suggestingIds = ref<Set<string>>(new Set())

// Suggestions state
const drawerVisible = ref(false)
const drawerTitle = ref('')
const suggestionLoading = ref(false)
const suggestionError = ref('')
const suggestionData = ref<any>(null)
const currentItem = ref<any>(null)

const suggestionFields = [
  { key: 'title', label: '标题优化', icon: '📝' },
  { key: 'price', label: '定价优化', icon: '💰' },
  { key: 'description', label: '描述优化', icon: '📋' },
  { key: 'images', label: '图片优化', icon: '🖼️' },
  { key: 'exposure', label: '曝光优化', icon: '🔍' },
]

function healthType(h: string) {
  return { excellent: 'success', good: '', warning: 'warning', critical: 'danger' }[h] || 'info'
}
function healthLabel(h: string) {
  return { excellent: '优秀', good: '良好', warning: '偏低', critical: '极差' }[h] || h
}

async function fetchData() {
  loading.value = true
  try {
    const { data } = await api.get('/analytics/item-health')
    healthItems.value = data.items || []
  } finally {
    loading.value = false
  }
}

async function handleBump(itemId: string) {
  bumpingIds.value = new Set([...bumpingIds.value, itemId])
  try {
    const { data } = await api.post(`/items/${itemId}/bump`)
    if (data.error) {
      ElMessage.error(data.error)
      return
    }
    ElMessage[data.success ? 'success' : 'warning'](data.message)
  } catch {
    ElMessage.error('擦亮失败')
  } finally {
    const next = new Set(bumpingIds.value)
    next.delete(itemId)
    bumpingIds.value = next
  }
}

async function handleBumpAll() {
  bumping.value = true
  try {
    const { data } = await api.post('/items/bump-all')
    if (data.error) {
      ElMessage.error(data.error)
      return
    }
    ElMessage.success(`擦亮完成: 成功${data.success ?? 0}件, 已擦亮${data.already ?? 0}件, 失败${data.fail ?? 0}件`)
    await fetchData()
  } catch {
    ElMessage.error('擦亮失败')
  } finally {
    bumping.value = false
  }
}

async function handleSync() {
  syncing.value = true
  try {
    const { data } = await api.post('/items/sync')
    ElMessage.success(`同步完成: ${data.synced} 件商品`)
    await fetchData()
  } catch {
    ElMessage.error('同步失败')
  } finally {
    syncing.value = false
  }
}

async function openSuggestions(row: any) {
  currentItem.value = row
  drawerTitle.value = row.title || '优化建议'
  drawerVisible.value = true
  suggestionError.value = ''
  suggestionData.value = null
  await fetchSuggestions(row.item_id, false)
}

async function fetchSuggestions(itemId: string, force: boolean) {
  suggestionLoading.value = true
  suggestingIds.value = new Set([...suggestingIds.value, itemId])
  try {
    const { data } = await api.get(`/items/${itemId}/suggestions`, { params: { force } })
    if (data.error) {
      suggestionError.value = data.error
      return
    }
    suggestionData.value = data
    suggestionError.value = ''
  } catch {
    suggestionError.value = '获取建议失败，请稍后重试'
  } finally {
    suggestionLoading.value = false
    const next = new Set(suggestingIds.value)
    next.delete(itemId)
    suggestingIds.value = next
  }
}

function refreshSuggestions() {
  if (currentItem.value) {
    fetchSuggestions(currentItem.value.item_id, true)
  }
}

onMounted(fetchData)
</script>

<style scoped>
.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-weight: 600;
  font-size: var(--text-base);
}

.card-actions {
  display: flex;
  gap: var(--space-2);
}

.metrics-bar {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-bottom: 16px;
}

.metric-item {
  text-align: center;
  padding: 10px 4px;
  background: var(--el-fill-color-light);
  border-radius: 8px;
}

.metric-value {
  font-size: 20px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.metric-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  margin-top: 4px;
}

.summary-alert {
  margin-bottom: 16px;
}

.suggestion-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.suggestion-card :deep(.el-card__body) {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 14px;
}

.card-icon {
  font-size: 20px;
  flex-shrink: 0;
  width: 32px;
  text-align: center;
  padding-top: 2px;
}

.card-label {
  font-weight: 600;
  font-size: 14px;
  margin-bottom: 4px;
  color: var(--el-text-color-primary);
}

.card-text {
  font-size: 13px;
  line-height: 1.6;
  color: var(--el-text-color-regular);
  white-space: pre-wrap;
}

.cache-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 20px;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.cache-info {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}
</style>
