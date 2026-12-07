<template>
  <div>
    <!-- Cookie Management -->
    <el-card class="section-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">Cookie 管理</span>
          <el-button
            size="small"
            @click="checkCookie"
            :loading="cookieChecking"
          >
            检查状态
          </el-button>
        </div>
      </template>

      <div class="cookie-status" v-if="cookieStatus !== null">
        <el-tag :type="cookieStatus.valid ? 'success' : 'danger'" size="large" effect="dark">
          {{ cookieStatus.valid ? 'Cookie 有效' : 'Cookie 无效' }}
        </el-tag>
        <span class="cookie-reason" v-if="cookieStatus.reason">{{ cookieStatus.reason }}</span>
      </div>

      <el-form class="cookie-form">
        <el-form-item label="Cookie 字符串">
          <el-input
            v-model="cookieInput"
            type="textarea"
            :rows="4"
            placeholder="从浏览器复制完整的 Cookie 字符串粘贴到此处"
          />
        </el-form-item>
        <el-form-item>
          <el-button
            type="primary"
            @click="updateCookie"
            :loading="cookieUpdating"
            :disabled="!cookieInput.trim()"
          >
            更新 Cookie
          </el-button>
          <span class="cookie-hint">
            在浏览器登录闲鱼 → F12 开发者工具 → Network → 任意请求 → 复制 Cookie 请求头的值
          </span>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- Prompt Management -->
    <el-card class="section-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">提示词管理</span>
        </div>
      </template>
      <el-tabs v-model="activePrompt" @tab-change="handleTabChange" class="prompt-tabs">
        <el-tab-pane v-for="p in prompts" :key="p.name" :label="promptLabels[p.name]" :name="p.name">
          <el-input
            v-model="p.content"
            type="textarea"
            :rows="16"
            class="prompt-editor"
          />
          <div class="prompt-actions">
            <el-button @click="resetPrompt(p.name)">重置</el-button>
            <el-button type="primary" @click="savePrompt(p.name)" :loading="saving">保存</el-button>
          </div>
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <!-- System Config -->
    <el-card class="section-card">
      <template #header>
        <div class="card-header">
          <span class="card-title">系统配置</span>
        </div>
      </template>
      <el-form :model="sysConfig" label-width="160px" class="config-form">
        <el-form-item label="心跳间隔 (秒)">
          <el-input-number v-model="sysConfig.heartbeat_interval" :min="5" />
        </el-form-item>
        <el-form-item label="心跳超时 (秒)">
          <el-input-number v-model="sysConfig.heartbeat_timeout" :min="1" />
        </el-form-item>
        <el-form-item label="Token 刷新间隔 (秒)">
          <el-input-number v-model="sysConfig.token_refresh_interval" :min="60" />
        </el-form-item>
        <el-form-item label="人工接管超时 (秒)">
          <el-input-number v-model="sysConfig.manual_mode_timeout" :min="60" />
        </el-form-item>
        <el-form-item label="消息过期时间 (毫秒)">
          <el-input-number v-model="sysConfig.message_expire_time" :min="10000" />
        </el-form-item>
        <el-form-item label="模拟人工输入">
          <el-switch v-model="sysConfig.simulate_human_typing" />
        </el-form-item>
        <el-form-item label="接管关键词">
          <el-input v-model="sysConfig.toggle_keywords" placeholder="多个关键词用逗号分隔" />
        </el-form-item>
        <el-form-item label="模型名称">
          <el-input v-model="sysConfig.model_name" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="saveConfig" :loading="savingConfig">保存配置</el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api'

const promptLabels: Record<string, string> = {
  classify: '分类路由', price: '价格专家', tech: '技术专家', default: '默认回复',
}

const prompts = ref<any[]>([])
const activePrompt = ref('classify')
const saving = ref(false)
const savingConfig = ref(false)
const sysConfig = reactive<Record<string, any>>({})

// Cookie management
const cookieInput = ref('')
const cookieStatus = ref<{ valid: boolean; reason: string } | null>(null)
const cookieChecking = ref(false)
const cookieUpdating = ref(false)

async function checkCookie() {
  cookieChecking.value = true
  try {
    const { data } = await api.get('/cookie/status')
    cookieStatus.value = data
    if (!data.valid) {
      ElMessage.warning(data.reason || 'Cookie 无效')
    } else {
      ElMessage.success('Cookie 有效')
    }
  } catch {
    ElMessage.error('检查失败')
  } finally {
    cookieChecking.value = false
  }
}

async function updateCookie() {
  if (!cookieInput.value.trim()) return
  cookieUpdating.value = true
  try {
    const { data } = await api.put('/cookie/update', { cookies_str: cookieInput.value.trim() })
    if (data.error) {
      ElMessage.error(data.error)
    } else {
      cookieStatus.value = { valid: data.valid, reason: data.message || '' }
      if (data.valid) {
        ElMessage.success('Cookie 更新成功')
        cookieInput.value = ''
      } else {
        ElMessage.warning(data.message || 'Cookie 已保存但无效')
      }
    }
  } catch {
    ElMessage.error('更新失败')
  } finally {
    cookieUpdating.value = false
  }
}

async function fetchPrompts() {
  const { data } = await api.get('/config/prompts')
  prompts.value = data
}

function handleTabChange() { /* no-op, content is reactive */ }

function resetPrompt(name: string) {
  const p = prompts.value.find(p => p.name === name)
  if (p) fetchPrompts()
}

async function savePrompt(name: string) {
  const p = prompts.value.find(p => p.name === name)
  if (!p) return
  saving.value = true
  try {
    await api.put(`/config/prompts/${name}`, { content: p.content })
    ElMessage.success('提示词已保存')
  } catch { ElMessage.error('保存失败') }
  finally { saving.value = false }
}

async function fetchConfig() {
  const { data } = await api.get('/config/system')
  Object.assign(sysConfig, data)
}

async function saveConfig() {
  savingConfig.value = true
  try {
    await api.put('/config/system', sysConfig)
    ElMessage.success('配置已保存（部分需重启生效）')
  } catch { ElMessage.error('保存失败') }
  finally { savingConfig.value = false }
}

onMounted(() => { fetchPrompts(); fetchConfig() })
</script>

<style scoped>
.section-card {
  margin-bottom: var(--space-5);
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-weight: 600;
  font-size: var(--text-base);
}

.prompt-tabs :deep(.el-tabs__header) {
  margin-bottom: var(--space-4);
}

.prompt-editor :deep(.el-textarea__inner) {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  line-height: 1.7;
  border-radius: var(--radius-md);
}

.prompt-actions {
  margin-top: var(--space-4);
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}

.config-form {
  max-width: 640px;
}

.cookie-status {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.cookie-reason {
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.cookie-form {
  max-width: 800px;
}

.cookie-hint {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  margin-left: var(--space-3);
}

.config-form :deep(.el-form-item__label) {
  font-weight: 500;
  color: var(--color-text-secondary);
}
</style>
