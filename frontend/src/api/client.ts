export type ApproachProspect = 'promising' | 'delicate' | 'difficult' | 'burned'

export type MatchOutcome = 'attention_won' | 'rebuffed' | 'burned'

export interface EdgeWeightBreakdown {
  weight: number
  recency_weighted_frequency: number
  sentiment_polarity: number
  formality_penalty: number
  reciprocity_ratio: number
  relationship_age_curve: number
  fam_factor: number
  raw_sentiment: number
  raw_formality_a_to_b: number
  raw_formality_b_to_a: number
  raw_reciprocity: number
  silent_days: number
  is_rotting: boolean
}

export interface Account {
  id: string
  name: string
  role: string
  title: string
  company_id: string | null
  company: string | null
  is_operative: boolean
  certified_nepo: boolean
  nepo_score?: number
  elo?: number | null
}

export interface AccountsResponse {
  accounts: Account[]
}

export interface RotNudge {
  edge_id: string
  user_id: string
  name: string
  title: string
  company: string | null
  prompt: string
}

export interface FeedPost {
  id: string
  author_id: string
  author_name: string
  author_title: string
  author_company: string | null
  author_certified_nepo: boolean
  content: string
  timestamp: string
  relationship_tag: string
  rank_position?: number
  edge_strength?: number
  weight_breakdown?: EdgeWeightBreakdown | null
}

export interface FeedResponse {
  user_id: string
  posts: FeedPost[]
  rot_nudges: RotNudge[]
}

export interface CreateFeedPostRequest {
  author_id: string
  content: string
}

export interface ChatMessage {
  id: string
  sender_id: string
  sender_name: string
  recipient_id: string
  content: string
  timestamp: string
}

export interface MessageThreadSummary {
  edge_id: string
  partner_id: string
  partner_name: string
  partner_title: string
  partner_company: string | null
  relationship_label: string
  last_message_preview: string
  last_message_at: string | null
  message_count: number
  is_rotting: boolean
  is_verified_family: boolean
  edge_strength?: number
  fam_factor?: number
  sentiment_polarity?: number
  formality_a_to_b?: number
  formality_b_to_a?: number
  reciprocity_ratio?: number
}

export interface MessageThreadsResponse {
  user_id: string
  threads: MessageThreadSummary[]
}

export interface MessageThreadDetailResponse {
  edge_id: string
  user_id: string
  partner_id: string
  partner_name: string
  partner_title: string
  partner_company: string | null
  relationship_label: string
  is_rotting: boolean
  is_verified_family: boolean
  messages: ChatMessage[]
  edge_strength?: number
  weight_breakdown?: EdgeWeightBreakdown | null
}

export interface SendMessageRequest {
  sender_id: string
  recipient_id: string
  content: string
}

export interface SendMessageResponse {
  edge_id: string
  message: ChatMessage
  is_rotting: boolean
  edge_strength_before?: number
  edge_strength_after?: number
}

export interface JobConnectionRef {
  id: string
  name: string
  title: string
  edge_strength: number
  within_company_influence: number
}

export interface Job {
  id: string
  title: string
  company_id: string
  company_name: string
  department: string
  team: string
  level: number
  hiring_manager_id: string
  hiring_manager_name: string
  description: string
  narration: string
  nepo_fit?: number
  anchor_term?: number
  sponsor_term?: number
  anchor_user?: JobConnectionRef | null
  sponsors?: JobConnectionRef[]
  org_distance?: number | null
}

export interface JobsResponse {
  user_id: string
  jobs: Job[]
}

export interface ProfileConnection {
  edge_id: string
  user_id: string
  name: string
  title: string
  company_name: string | null
  relationship_label: string
  family_status: string
  family_subtype: string | null
  certified_nepo: boolean
  is_rotting: boolean
  edge_strength?: number
  fam_factor?: number
  weight_breakdown?: EdgeWeightBreakdown
}

export interface PendingFamilyClaim {
  edge_id: string
  claimant_id: string
  claimant_name: string
  claimant_title: string
  family_subtype: string | null
  relationship_label: string
}

export interface ProfileResponse {
  id: string
  name: string
  title: string
  company_id: string | null
  company_name: string | null
  certified_nepo: boolean
  connections: ProfileConnection[]
  pending_family_claims: PendingFamilyClaim[]
  nepo_score?: number
  global_rank?: number
  within_company_influence?: number | null
}

export interface FamilyConfirmRequest {
  user_id: string
  edge_id: string
  confirm: boolean
}

export interface FamilyConfirmResponse {
  edge_id: string
  user_id: string
  family_status: string
  certified_nepo: boolean
  relationship_label: string
  fam_factor_before?: number
  fam_factor_after?: number
  nepo_score_before?: number
  nepo_score_after?: number
  nepo_score_delta?: number
}

export interface HoneypotTarget {
  executive_id: string
  name: string
  title: string
  company_id: string
  company_name: string
  industry: string
  prospect: ApproachProspect
  dossier_summary: string
  dossier_bullets: string[]
  operative_elo?: number
  target_elo?: number
  expected_win_prob?: number
  k_stakes?: number
  pairing_prob?: number
  approach_difficulty_score?: number
  industry_sim?: number
}

export interface HoneypotTargetsResponse {
  operative_id: string
  targets: HoneypotTarget[]
}

export interface MatchEvent {
  match_id: string
  timestamp: string
  operative_id: string
  executive_id: string
  outcome: MatchOutcome
  k_used: number
  r_op_before: number
  r_op_after: number
  r_exec_before: number
  r_exec_after: number
  note: string
}

export interface HoneypotApproachRequest {
  operative_id: string
  executive_id: string
  message?: string
}

export interface HoneypotApproachResponse {
  operative_id: string
  executive_id: string
  outcome: MatchOutcome
  outcome_text: string
  edge_id?: string | null
  elo_delta_op?: number
  elo_delta_exec?: number
  k_used?: number
  operative_elo_after?: number
  executive_elo_after?: number
  ledger_entry?: MatchEvent
}

export interface InspectorGraphNode {
  id: string
  name: string
  title: string
  company_id: string | null
  company_name: string | null
  level: number | null
  certified_nepo: boolean
  nepo_score: number
  global_rank: number
  is_operative: boolean
  within_company_influence: number | null
  elo: number | null
}

export interface InspectorGraphEdge {
  id: string
  source: string
  target: string
  relationship_label: string
  family_status: string
  family_subtype: string | null
  is_verified_family: boolean
  is_unverified_family: boolean
  is_divorced: boolean
  is_rotting: boolean
  silent_days: number
  fam_factor: number
  edge_strength: number
  weight_breakdown: EdgeWeightBreakdown
}

export interface InspectorGraphResponse {
  focus_user_id: string | null
  nodes: InspectorGraphNode[]
  edges: InspectorGraphEdge[]
}

export interface InspectorPathHop {
  from_user_id: string
  to_user_id: string
  from_name: string
  to_name: string
  edge_id: string
  relationship_label: string
  weight: number
  fam_factor: number
  cost: number
}

export interface InspectorPathResponse {
  from_id: string
  to_id: string
  hops: InspectorPathHop[]
  total_cost: number
  total_strength: number
}

export interface InspectorLedgerResponse {
  entries: MatchEvent[]
  ratings: Record<string, number>
}

export interface InspectorResetResponse {
  status: string
  seed: number
  ledger_count: number
}

export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function buildUrl(
  path: string,
  params: Record<string, string | number | boolean | undefined | null> = {},
  inspector = false
): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  }
  if (inspector) {
    search.set('inspector', '1')
  }
  const qs = search.toString()
  return qs ? `${path}?${qs}` : path
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) {
    let detail = `Request failed (${response.status})`
    try {
      const errBody = (await response.json()) as { detail?: string }
      if (errBody?.detail) {
        detail = errBody.detail
      }
    } catch {
      // Ignore JSON parse errors on error bodies
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

export function fetchAccounts(
  inspector = false,
  includeAll = false
): Promise<AccountsResponse> {
  return requestJson<AccountsResponse>(
    buildUrl('/api/accounts', includeAll ? { include_all: true } : {}, inspector)
  )
}

export function fetchFeed(userId: string, inspector = false): Promise<FeedResponse> {
  return requestJson<FeedResponse>(buildUrl('/api/feed', { user_id: userId }, inspector))
}

export function createFeedPost(
  payload: CreateFeedPostRequest,
  inspector = false
): Promise<FeedPost> {
  return requestJson<FeedPost>(buildUrl('/api/feed/posts', {}, inspector), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function fetchMessageThreads(
  userId: string,
  inspector = false
): Promise<MessageThreadsResponse> {
  return requestJson<MessageThreadsResponse>(
    buildUrl('/api/messages/threads', { user_id: userId }, inspector)
  )
}

export function fetchThreadDetail(
  edgeId: string,
  userId: string,
  inspector = false
): Promise<MessageThreadDetailResponse> {
  return requestJson<MessageThreadDetailResponse>(
    buildUrl(
      `/api/messages/threads/${encodeURIComponent(edgeId)}`,
      { user_id: userId },
      inspector
    )
  )
}

export function sendMessage(
  payload: SendMessageRequest,
  inspector = false
): Promise<SendMessageResponse> {
  return requestJson<SendMessageResponse>(buildUrl('/api/messages/send', {}, inspector), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function fetchJobs(userId: string, inspector = false): Promise<JobsResponse> {
  return requestJson<JobsResponse>(buildUrl('/api/jobs', { user_id: userId }, inspector))
}

export function fetchProfile(
  profileId: string,
  viewerId?: string,
  inspector = false
): Promise<ProfileResponse> {
  return requestJson<ProfileResponse>(
    buildUrl(
      `/api/profiles/${encodeURIComponent(profileId)}`,
      viewerId ? { viewer_id: viewerId } : {},
      inspector
    )
  )
}

export function confirmFamilyClaim(
  payload: FamilyConfirmRequest,
  inspector = false
): Promise<FamilyConfirmResponse> {
  return requestJson<FamilyConfirmResponse>(
    buildUrl('/api/family/confirm', {}, inspector),
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  )
}

export function fetchHoneypotTargets(
  operativeId: string,
  inspector = false
): Promise<HoneypotTargetsResponse> {
  return requestJson<HoneypotTargetsResponse>(
    buildUrl('/api/honeypot/targets', { operative_id: operativeId }, inspector)
  )
}

export async function fetchHoneypotTargetForExecutive(
  operativeId: string,
  executiveId: string,
  inspector = false
): Promise<HoneypotTarget | null> {
  try {
    return await requestJson<HoneypotTarget>(
      buildUrl(
        `/api/honeypot/target/${encodeURIComponent(executiveId)}`,
        { operative_id: operativeId },
        inspector
      )
    )
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      return null
    }
    throw err
  }
}

export function executeHoneypotApproach(
  payload: HoneypotApproachRequest,
  inspector = false
): Promise<HoneypotApproachResponse> {
  return requestJson<HoneypotApproachResponse>(
    buildUrl('/api/honeypot/approach', {}, inspector),
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }
  )
}

export function fetchInspectorGraph(userId?: string): Promise<InspectorGraphResponse> {
  return requestJson<InspectorGraphResponse>(
    buildUrl('/api/inspector/graph', userId ? { user_id: userId } : {}, false)
  )
}

export function fetchPathToPower(
  fromId: string,
  toId: string
): Promise<InspectorPathResponse> {
  return requestJson<InspectorPathResponse>(
    buildUrl('/api/inspector/path', { from_id: fromId, to_id: toId }, false)
  )
}

export function fetchInspectorLedger(): Promise<InspectorLedgerResponse> {
  return requestJson<InspectorLedgerResponse>('/api/inspector/ledger')
}

export function resetDemoState(): Promise<InspectorResetResponse> {
  return requestJson<InspectorResetResponse>('/api/inspector/reset', {
    method: 'POST',
  })
}
