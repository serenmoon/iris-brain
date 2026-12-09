import { apiGet, apiPost } from './request'

interface ApiBaseResponse {
  success: boolean
  error?: string
}

function checkSuccess(response: ApiBaseResponse, errorMsg: string): void {
  if (!response.success) {
    throw new Error(response.error || errorMsg)
  }
}

/** 情绪中枢自身状态 */
export interface EmotionSelfState {
  base_libido: number
  base_aggression: number
  current_libido: number
  current_aggression: number
  last_update: number
}

/** 情绪中枢汇总 */
export interface EmotionStat {
  available: boolean
  reason?: string
  user_count?: number
  avg_affection?: number
  self_state?: EmotionSelfState
  persona_id?: string
  personas?: string[]
}

/** 单用户的情绪状态 */
export interface EmotionUser {
  user_id: string
  persona_id: string
  base_libido: number
  base_aggression: number
  current_libido: number
  current_aggression: number
  affection: number
  turn_count: number
  last_interaction: number
  last_update: number
  towards_user: string
}

/** 知识层健康 */
export interface KbStat {
  available: boolean
  reason?: string
  source_names?: string[]
  top_k?: number
  search_count?: number
  degraded_count?: number
  last_search_at?: number
  last?: {
    requested: number
    healthy: number
    hits: number
    degraded: boolean
    coverage_incomplete: boolean
    missing: string[]
    broken: string[][]
    partial_sources: string[]
    failed: boolean
    notes: string[]
  } | null
}

/** 推断后端 */
export interface LlmStat {
  available: boolean
  reason?: string
  backend?: string
  backend_isolated?: boolean
  governor?: Record<string, any>
}

export interface BrainOverview {
  emotion: EmotionStat
  kb: KbStat
  llm: LlmStat
}

export async function getBrainOverview(personaId?: string): Promise<BrainOverview> {
  const params: Record<string, any> = {}
  if (personaId) params.persona_id = personaId
  const response = await apiGet<any>('brain/overview', params)
  checkSuccess(response, '获取大脑状态失败')
  return {
    emotion: response.emotion || { available: false },
    kb: response.kb || { available: false },
    llm: response.llm || { available: false }
  }
}

export async function getEmotionUsers(
  personaId = 'default',
  limit = 200
): Promise<{
  users: EmotionUser[]
  count: number
  buckets: Record<string, number>
}> {
  const response = await apiGet<any>('brain/emotion/users', {
    persona_id: personaId,
    limit
  })
  checkSuccess(response, '获取用户情绪失败')
  return {
    users: response.users || [],
    count: response.count || 0,
    buckets: response.buckets || {}
  }
}

export async function resetEmotion(
  userId: string,
  personaId = 'default'
): Promise<void> {
  const response = await apiPost<any>('brain/emotion/reset', {
    user_id: userId,
    persona_id: personaId
  })
  checkSuccess(response, '重置用户情绪失败')
}

export async function probeKnowledge(q?: string): Promise<{
  query: string
  outcome: Record<string, any>
  preview: string
}> {
  const params: Record<string, any> = {}
  if (q) params.q = q
  const response = await apiGet<any>('brain/kb/probe', params)
  checkSuccess(response, '知识探针失败')
  return {
    query: response.query || '',
    outcome: response.outcome || {},
    preview: response.preview || ''
  }
}
