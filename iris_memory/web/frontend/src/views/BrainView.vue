<template>
  <div class="brain-view">
    <v-card color="surface" variant="flat" class="iris-hero-card mb-3">
      <v-card-title class="d-flex align-center iris-section-title">
        <v-icon icon="mdi-brain" color="primary" class="mr-2" />
        大脑状态
        <v-spacer />
        <v-chip
          v-if="lastUpdated"
          size="small"
          variant="tonal"
          class="mr-2"
          prepend-icon="mdi-clock-outline"
        >
          {{ lastUpdated }}
        </v-chip>
        <v-btn
          color="primary"
          variant="tonal"
          size="small"
          prepend-icon="mdi-refresh"
          :loading="loading"
          @click="loadAll"
        >
          刷新
        </v-btn>
      </v-card-title>
      <v-card-text class="pt-0">
        <v-alert type="info" variant="tonal" density="compact">
          <div class="text-body-2">
            观察大脑的三块新增能力：<strong>情绪中枢</strong>（双驱状态与好感演化）、
            <strong>知识层</strong>（外部知识检索健康）、<strong>推断后端</strong>（模型调用通道）。
            除「重置情绪」外均为只读观察。
          </div>
        </v-alert>
      </v-card-text>
    </v-card>

    <v-tabs v-model="tab" color="primary" density="compact" class="mb-3">
      <v-tab value="emotion" prepend-icon="mdi-emoticon-outline">情绪中枢</v-tab>
      <v-tab value="kb" prepend-icon="mdi-book-open-variant">知识层</v-tab>
      <v-tab value="llm" prepend-icon="mdi-transit-connection-variant">推断后端</v-tab>
    </v-tabs>

    <v-progress-linear v-if="loading" indeterminate color="primary" class="mb-3" />

    <!-- ============================ 情绪 ============================ -->
    <v-window v-model="tab">
      <v-window-item value="emotion">
        <v-alert
          v-if="!overview.emotion.available"
          type="warning"
          variant="tonal"
          density="compact"
          class="mb-3"
        >
          {{ overview.emotion.reason || '情绪中枢未启用' }}
          （配置项：<code>emotion.enable</code>）
        </v-alert>

        <template v-else>
          <v-row dense class="mb-2">
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">受影响的用户</div>
                <div class="stat-value">{{ overview.emotion.user_count ?? 0 }}</div>
                <div class="stat-hint">已有情绪档案</div>
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">平均好感</div>
                <div class="stat-value">{{ (overview.emotion.avg_affection ?? 0).toFixed(1) }}</div>
                <v-progress-linear
                  :model-value="overview.emotion.avg_affection ?? 0"
                  color="pink"
                  height="5"
                  rounded
                  class="mt-2"
                />
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">自身力比多</div>
                <div class="stat-value">
                  {{ (overview.emotion.self_state?.current_libido ?? 0).toFixed(1) }}
                  <span class="stat-sub">/ 基线 {{ (overview.emotion.self_state?.base_libido ?? 0).toFixed(1) }}</span>
                </div>
                <v-progress-linear
                  :model-value="drivePercent(overview.emotion.self_state?.current_libido)"
                  color="teal"
                  height="5"
                  rounded
                  class="mt-2"
                />
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">自身攻击性</div>
                <div class="stat-value">
                  {{ (overview.emotion.self_state?.current_aggression ?? 0).toFixed(1) }}
                  <span class="stat-sub">/ 基线 {{ (overview.emotion.self_state?.base_aggression ?? 0).toFixed(1) }}</span>
                </div>
                <v-progress-linear
                  :model-value="drivePercent(overview.emotion.self_state?.current_aggression)"
                  color="deep-orange"
                  height="5"
                  rounded
                  class="mt-2"
                />
              </v-card>
            </v-col>
          </v-row>

          <v-card color="surface" variant="flat" class="mb-3">
            <v-card-title class="d-flex align-center text-body-1">
              好感分布
              <v-spacer />
              <v-select
                v-model="personaId"
                :items="personaOptions"
                density="compact"
                variant="outlined"
                hide-details
                style="max-width: 200px"
                @update:model-value="loadUsers"
              />
            </v-card-title>
            <v-card-text>
              <div v-for="(count, label) in users.buckets" :key="label" class="bucket-row">
                <span class="bucket-label">{{ label }}</span>
                <v-progress-linear
                  :model-value="bucketPercent(count)"
                  :color="bucketColor(String(label))"
                  height="16"
                  rounded
                  class="bucket-bar"
                >
                  <span class="bucket-count">{{ count }}</span>
                </v-progress-linear>
              </div>
            </v-card-text>
          </v-card>

          <v-card color="surface" variant="flat">
            <v-card-title class="text-body-1">用户情绪明细</v-card-title>
            <v-card-text class="pt-0">
              <v-alert
                v-if="!users.users.length"
                type="info"
                variant="tonal"
                density="compact"
              >
                暂无用户情绪档案。产生一次对话后会自动建立。
              </v-alert>
              <v-table v-else density="compact" class="brain-table">
                <thead>
                  <tr>
                    <th>用户</th>
                    <th>情绪标签</th>
                    <th class="text-right">好感</th>
                    <th class="text-right">他力</th>
                    <th class="text-right">他攻</th>
                    <th class="text-right">轮次</th>
                    <th>最近互动</th>
                    <th class="text-right">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="u in users.users" :key="u.user_id + u.persona_id">
                    <td class="mono-cell">{{ u.user_id }}</td>
                    <td>{{ u.towards_user || '—' }}</td>
                    <td class="text-right mono-cell">{{ u.affection.toFixed(1) }}</td>
                    <td class="text-right mono-cell">{{ u.current_libido.toFixed(1) }}</td>
                    <td class="text-right mono-cell">{{ u.current_aggression.toFixed(1) }}</td>
                    <td class="text-right mono-cell">{{ u.turn_count }}</td>
                    <td class="text-caption">{{ formatTs(u.last_interaction) }}</td>
                    <td class="text-right">
                      <v-btn
                        size="x-small"
                        variant="text"
                        color="warning"
                        :loading="resetting === u.user_id"
                        @click="handleReset(u.user_id)"
                      >
                        重置
                      </v-btn>
                    </td>
                  </tr>
                </tbody>
              </v-table>
            </v-card-text>
          </v-card>
        </template>
      </v-window-item>

      <!-- ============================ 知识 ============================ -->
      <v-window-item value="kb">
        <v-alert
          v-if="!overview.kb.available"
          type="warning"
          variant="tonal"
          density="compact"
          class="mb-3"
        >
          {{ overview.kb.reason || '知识层未启用' }}
          （配置项：<code>kb.enable</code> 与 <code>kb.sources</code>）
        </v-alert>

        <template v-else>
          <v-row dense class="mb-2">
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">知识源</div>
                <div class="stat-value">{{ overview.kb.source_names?.length ?? 0 }}</div>
                <div class="stat-hint">已配置的知识库</div>
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">累计检索</div>
                <div class="stat-value">{{ overview.kb.search_count ?? 0 }}</div>
                <div class="stat-hint">次</div>
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">降级次数</div>
                <div class="stat-value" :class="{ 'text-warning': (overview.kb.degraded_count ?? 0) > 0 }">
                  {{ overview.kb.degraded_count ?? 0 }}
                </div>
                <div class="stat-hint">检索时发现缺失/损坏</div>
              </v-card>
            </v-col>
            <v-col cols="12" sm="6" md="3">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">最近检索</div>
                <div class="stat-value small">{{ formatTs(overview.kb.last_search_at) || '—' }}</div>
                <div class="stat-hint">上次触发时间</div>
              </v-card>
            </v-col>
          </v-row>

          <v-card color="surface" variant="flat" class="mb-3">
            <v-card-title class="text-body-1">知识源名单</v-card-title>
            <v-card-text class="pt-0">
              <div v-if="!overview.kb.source_names?.length" class="text-body-2 text-medium-emphasis">
                未配置知识源，请在插件配置的「知识层 → 检索哪些知识库」中填写。
              </div>
              <div v-else class="d-flex flex-wrap ga-2">
                <v-chip
                  v-for="name in overview.kb.source_names"
                  :key="name"
                  :color="sourceColor(name)"
                  variant="tonal"
                  size="small"
                  prepend-icon="mdi-database"
                >
                  {{ name }}
                </v-chip>
              </div>
            </v-card-text>
          </v-card>

          <v-card color="surface" variant="flat" class="mb-3">
            <v-card-title class="text-body-1">最近一次检索健康</v-card-title>
            <v-card-text class="pt-0">
              <div v-if="!overview.kb.last" class="text-body-2 text-medium-emphasis">
                尚无检索记录。可在下方运行一次探针。
              </div>
              <template v-else>
                <div class="d-flex flex-wrap ga-2 mb-2">
                  <v-chip
                    :color="healthColor"
                    variant="tonal"
                    size="small"
                    :prepend-icon="healthIcon"
                  >
                    {{ healthLabel }}
                  </v-chip>
                  <v-chip size="small" variant="tonal">命中 {{ overview.kb.last.hits }} 条</v-chip>
                  <v-chip size="small" variant="tonal">
                    健康 {{ overview.kb.last.healthy }}/{{ overview.kb.last.requested }}
                  </v-chip>
                </div>
                <v-alert
                  v-if="overview.kb.last.missing.length"
                  type="error"
                  variant="tonal"
                  density="compact"
                  class="mb-2"
                >
                  配置里写了但找不到：<strong>{{ overview.kb.last.missing.join('、') }}</strong>
                </v-alert>
                <v-alert
                  v-if="overview.kb.last.broken.length"
                  type="error"
                  variant="tonal"
                  density="compact"
                  class="mb-2"
                >
                  存在但初始化失败：
                  <strong>{{ overview.kb.last.broken.map(b => b[0]).join('、') }}</strong>
                  <div class="text-caption mt-1">
                    {{ overview.kb.last.broken.map(b => `${b[0]}: ${b[1]}`).join('；') }}
                  </div>
                </v-alert>
                <v-alert
                  v-if="overview.kb.last.partial_sources.length"
                  type="warning"
                  variant="tonal"
                  density="compact"
                  class="mb-2"
                >
                  无结果的知识源：<strong>{{ overview.kb.last.partial_sources.join('、') }}</strong>
                  <div class="text-caption mt-1">
                    可能是本来就没有相关内容，也可能被宿主静默丢弃——无法区分，因此注入时会加免责说明。
                  </div>
                </v-alert>
                <v-alert
                  v-if="overview.kb.last.failed"
                  type="error"
                  variant="tonal"
                  density="compact"
                  class="mb-2"
                >
                  检索调用本身失败
                </v-alert>
                <div v-if="overview.kb.last.notes.length" class="text-caption text-medium-emphasis">
                  探针记录：{{ overview.kb.last.notes.join(' · ') }}
                </div>
              </template>
            </v-card-text>
          </v-card>

          <v-card color="surface" variant="flat">
            <v-card-title class="text-body-1">运行探针</v-card-title>
            <v-card-text class="pt-0">
              <div class="text-body-2 text-medium-emphasis mb-2">
                用一条查询立即验证知识库是否真的连得上，不必等到真实对话。
              </div>
              <div class="d-flex ga-2 flex-wrap align-center">
                <v-text-field
                  v-model="probeQuery"
                  density="compact"
                  variant="outlined"
                  hide-details
                  placeholder="输入查询词（默认「测试」）"
                  style="max-width: 360px"
                  @keyup.enter="handleProbe"
                />
                <v-btn
                  color="primary"
                  variant="tonal"
                  size="small"
                  prepend-icon="mdi-magnify"
                  :loading="probing"
                  @click="handleProbe"
                >
                  运行
                </v-btn>
              </div>
              <v-alert
                v-if="probeResult"
                type="info"
                variant="tonal"
                density="compact"
                class="mt-3"
              >
                <div class="text-caption mb-1">查询：{{ probeResult.query }}</div>
                <pre class="probe-pre">{{ probeResult.preview || '（无命中，不会注入任何内容）' }}</pre>
              </v-alert>
            </v-card-text>
          </v-card>
        </template>
      </v-window-item>

      <!-- ============================ 推断 ============================ -->
      <v-window-item value="llm">
        <v-alert
          v-if="!overview.llm.available"
          type="warning"
          variant="tonal"
          density="compact"
          class="mb-3"
        >
          {{ overview.llm.reason || 'LLMManager 未就绪' }}
        </v-alert>

        <template v-else>
          <v-row dense class="mb-2">
            <v-col cols="12" md="6">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">当前后端</div>
                <div class="stat-value small">{{ overview.llm.backend || '—' }}</div>
                <div class="stat-hint">
                  推断层已解耦：业务代码只依赖 <code>InferenceBackend</code> 协议，
                  宿主接触面集中在 <code>backends/astrbot.py</code>
                </div>
              </v-card>
            </v-col>
            <v-col cols="12" md="6">
              <v-card color="surface" variant="flat" class="pa-3 stat-card">
                <div class="stat-label">同时进行中</div>
                <div class="stat-value">{{ overview.llm.governor?.in_flight ?? 0 }}</div>
                <div class="stat-hint">
                  队列深度 {{ overview.llm.governor?.queue_depth ?? 0 }}
                </div>
              </v-card>
            </v-col>
          </v-row>

          <v-card color="surface" variant="flat">
            <v-card-title class="text-body-1">并发与队列</v-card-title>
            <v-card-text class="pt-0">
              <div v-if="!governorEntries.length" class="text-body-2 text-medium-emphasis">
                暂无调度指标。
              </div>
              <v-table v-else density="compact" class="brain-table">
                <thead>
                  <tr>
                    <th>指标</th>
                    <th class="text-right">值</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="[key, value] in governorEntries" :key="key">
                    <td class="mono-cell">{{ governorLabel(key) }}</td>
                    <td class="text-right mono-cell">{{ formatGovernorValue(value) }}</td>
                  </tr>
                </tbody>
              </v-table>
            </v-card-text>
          </v-card>
        </template>
      </v-window-item>
    </v-window>

    <v-snackbar v-model="showSnackbar" :color="snackbarColor" :timeout="3000" location="top">
      {{ snackbarText }}
    </v-snackbar>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  getBrainOverview,
  getEmotionUsers,
  resetEmotion,
  probeKnowledge,
  type BrainOverview,
  type EmotionUser
} from '@/api/brain'

const tab = ref<'emotion' | 'kb' | 'llm'>('emotion')

const overview = ref<BrainOverview>({
  emotion: { available: false },
  kb: { available: false },
  llm: { available: false }
})

const users = ref<{ users: EmotionUser[]; count: number; buckets: Record<string, number> }>({
  users: [],
  count: 0,
  buckets: {}
})

const personaId = ref('default')
const loading = ref(false)
const resetting = ref('')
const lastUpdated = ref('')

const probeQuery = ref('')
const probing = ref(false)
const probeResult = ref<{ query: string; preview: string } | null>(null)

const showSnackbar = ref(false)
const snackbarText = ref('')
const snackbarColor = ref('success')

const personaOptions = computed(() => {
  const list = overview.value.emotion.personas || []
  return list.length ? list : ['default']
})

// ---------------------------------------------------------------- 情绪

const drivePercent = (value?: number) => {
  // 驱力范围 0~50，换算成百分比便于画进度条
  return Math.max(0, Math.min(100, ((value ?? 0) / 50) * 100))
}

const bucketPercent = (count: number) => {
  const total = Object.values(users.value.buckets).reduce((sum, n) => sum + n, 0)
  if (!total) return 0
  return Math.round((count / total) * 100)
}

const bucketColor = (label: string) => {
  if (label.startsWith('(0,')) return 'error'
  if (label.startsWith('[20,')) return 'warning'
  if (label.startsWith('[40,')) return 'grey'
  if (label.startsWith('[60,')) return 'teal'
  return 'pink'
}

const formatTs = (ts?: number) => {
  if (!ts) return ''
  const date = new Date(ts * 1000)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

const sourceColor = (name: string) => {
  const missing = overview.value.kb.last?.missing || []
  const broken = (overview.value.kb.last?.broken || []).map(b => b[0])
  const partial = overview.value.kb.last?.partial_sources || []
  if (missing.includes(name) || broken.includes(name)) return 'error'
  if (partial.includes(name)) return 'warning'
  return 'success'
}

// ---------------------------------------------------------------- 知识

const healthLabel = computed(() => {
  const last = overview.value.kb.last
  if (!last) return '无记录'
  if (last.failed) return '检索失败'
  if (last.degraded) return '已降级'
  if (last.coverage_incomplete) return '覆盖不完整'
  return '健康'
})

const healthColor = computed(() => {
  const last = overview.value.kb.last
  if (!last) return 'grey'
  if (last.failed || last.degraded) return 'error'
  if (last.coverage_incomplete) return 'warning'
  return 'success'
})

const healthIcon = computed(() => {
  const last = overview.value.kb.last
  if (!last) return 'mdi-help-circle-outline'
  if (last.failed || last.degraded) return 'mdi-alert-circle-outline'
  if (last.coverage_incomplete) return 'mdi-alert-outline'
  return 'mdi-check-circle-outline'
})

// ---------------------------------------------------------------- 推断

const GOVERNOR_LABELS: Record<string, string> = {
  in_flight: '进行中',
  queue_depth: '队列深度',
  queue_depth_by_priority: '按优先级队列',
  global_concurrency: '全局并发上限',
  provider_concurrency: '单 Provider 并发上限',
  active_providers: '活跃 Provider 数',
  circuit_open: '熔断中',
  completed: '累计完成',
  failed: '累计失败',
  retries: '重试次数',
  singleflight_joins: '单飞合并次数'
}

const governorLabel = (key: string) => GOVERNOR_LABELS[key] || key

const governorEntries = computed(() => {
  const gov = overview.value.llm.governor
  if (!gov) return [] as [string, any][]
  return Object.entries(gov).filter(([, v]) => v !== null && v !== undefined)
})

const formatGovernorValue = (value: any): string => {
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

// ---------------------------------------------------------------- 动作

const notify = (text: string, color = 'success') => {
  snackbarText.value = text
  snackbarColor.value = color
  showSnackbar.value = true
}

const loadUsers = async () => {
  if (!overview.value.emotion.available) return
  try {
    const data = await getEmotionUsers(personaId.value)
    users.value = data
  } catch (e: any) {
    notify(e?.message || '获取用户情绪失败', 'error')
  }
}

const loadAll = async () => {
  loading.value = true
  try {
    overview.value = await getBrainOverview(personaId.value)
    if (overview.value.emotion.available) {
      await loadUsers()
    }
    const now = new Date()
    const pad = (n: number) => String(n).padStart(2, '0')
    lastUpdated.value = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`
  } catch (e: any) {
    notify(e?.message || '获取大脑状态失败', 'error')
  } finally {
    loading.value = false
  }
}

const handleReset = async (userId: string) => {
  resetting.value = userId
  try {
    await resetEmotion(userId, personaId.value)
    notify(`已重置 ${userId} 的情绪`)
    await loadAll()
  } catch (e: any) {
    notify(e?.message || '重置失败', 'error')
  } finally {
    resetting.value = ''
  }
}

const handleProbe = async () => {
  probing.value = true
  probeResult.value = null
  try {
    const result = await probeKnowledge(probeQuery.value || undefined)
    probeResult.value = { query: result.query, preview: result.preview }
    await loadAll()
  } catch (e: any) {
    notify(e?.message || '知识探针失败', 'error')
  } finally {
    probing.value = false
  }
}

const handleRefresh = () => {
  loadAll()
}

onMounted(() => {
  loadAll()
  window.addEventListener('iris:refresh', handleRefresh)
})

onUnmounted(() => {
  window.removeEventListener('iris:refresh', handleRefresh)
})
</script>

<style scoped>
.stat-card {
  border-radius: 10px !important;
  height: 100%;
}

.stat-label {
  font-size: 0.78rem;
  color: rgba(var(--v-theme-on-surface), 0.6);
  margin-bottom: 4px;
}

.stat-value {
  font-size: 1.6rem;
  font-weight: 700;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}

.stat-value.small {
  font-size: 1rem;
  font-weight: 600;
  word-break: break-all;
}

.stat-sub {
  font-size: 0.75rem;
  font-weight: 400;
  color: rgba(var(--v-theme-on-surface), 0.5);
}

.stat-hint {
  font-size: 0.72rem;
  color: rgba(var(--v-theme-on-surface), 0.5);
  margin-top: 4px;
}

.bucket-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 6px;
}

.bucket-label {
  width: 82px;
  flex-shrink: 0;
  font-size: 0.75rem;
  color: rgba(var(--v-theme-on-surface), 0.7);
  font-variant-numeric: tabular-nums;
}

.bucket-bar {
  flex: 1;
  min-width: 0;
}

.bucket-count {
  font-size: 0.7rem;
  font-weight: 600;
  color: rgba(var(--v-theme-on-surface), 0.75);
  padding-right: 6px;
}

.brain-table {
  font-size: 0.8rem;
}

.mono-cell {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.probe-pre {
  background: rgba(var(--v-theme-on-surface), 0.05);
  border-radius: 6px;
  padding: 8px 10px;
  font-size: 0.76rem;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
  max-height: 260px;
  overflow-y: auto;
  margin: 0;
}
</style>
