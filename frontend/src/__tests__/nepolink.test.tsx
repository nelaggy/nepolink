import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'

// ---------------------------------------------------------------------------
// Realistic Fixtures Matching backend/app/models/api.py
// ---------------------------------------------------------------------------

const ACCOUNTS_PUBLIC = {
  accounts: [
    {
      id: 'usr_chloe_vance',
      name: 'Chloe Vance',
      role: 'Associate Product Manager',
      title: 'Associate Product Manager',
      company_id: 'cmp_meridian',
      company: 'Meridian AI',
      is_operative: false,
      certified_nepo: true,
    },
    {
      id: 'usr_elena_rostova',
      name: 'Elena Rostova',
      role: 'Fractional SaaS CFO',
      title: 'Fractional SaaS CFO',
      company_id: null,
      company: null,
      is_operative: true,
      certified_nepo: false,
    },
    {
      id: 'usr_dave_miller',
      name: 'Dave Miller',
      role: 'VP Finance',
      title: 'VP Finance',
      company_id: 'cmp_apex',
      company: 'Apex Cloud',
      is_operative: false,
      certified_nepo: false,
    },
  ],
}

const ACCOUNTS_INSPECTOR = {
  accounts: [
    { ...ACCOUNTS_PUBLIC.accounts[0], nepo_score: 87.4, elo: null },
    { ...ACCOUNTS_PUBLIC.accounts[1], nepo_score: 41.2, elo: 1642.0 },
    { ...ACCOUNTS_PUBLIC.accounts[2], nepo_score: 68.9, elo: 1588.0 },
  ],
}

const WEIGHT_BREAKDOWN_UNCLE = {
  weight: 0.91,
  recency_weighted_frequency: 0.94,
  sentiment_polarity: 1.12,
  formality_penalty: 0.98,
  reciprocity_ratio: 1.05,
  relationship_age_curve: 1.0,
  fam_factor: 1.25,
  raw_sentiment: 0.78,
  raw_formality_a_to_b: 0.22,
  raw_formality_b_to_a: 0.25,
  raw_reciprocity: 0.92,
  silent_days: 4.0,
  is_rotting: false,
}

const WEIGHT_BREAKDOWN_STRANGER = {
  weight: 0.04,
  recency_weighted_frequency: 0.1,
  sentiment_polarity: 0.8,
  formality_penalty: 0.7,
  reciprocity_ratio: 0.35,
  relationship_age_curve: 0.4,
  fam_factor: 1.0,
  raw_sentiment: 0.05,
  raw_formality_a_to_b: 0.85,
  raw_formality_b_to_a: 0.88,
  raw_reciprocity: 0.1,
  silent_days: 120.0,
  is_rotting: false,
}

function makeFeed(userId: string, inspector: boolean, state: MockState) {
  const chloePosts = [
    ...state.createdPosts.filter((p) => p.author_id === 'usr_chloe_vance'),
    {
      id: 'post_uncle_1',
      author_id: 'usr_uncle_stripe',
      author_name: 'Richard Vance',
      author_title: 'VP Engineering',
      author_company: 'Stripe',
      author_certified_nepo: true,
      content: 'Thrilled to expand Core Payments at Stripe this quarter. Always room for family talent.',
      timestamp: '2026-04-01T14:00:00Z',
      relationship_tag: 'close family',
      ...(inspector
        ? {
            rank_position: 1,
            edge_strength: 0.91,
            weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
          }
        : {}),
    },
    {
      id: 'post_stranger_2',
      author_id: 'usr_stranger_brad',
      author_name: 'Brad Hustle',
      author_title: 'Founder',
      author_company: 'SynergyAI',
      author_certified_nepo: false,
      content: '10 things cold-applying taught me about B2B SaaS grit.',
      timestamp: '2026-04-02T09:00:00Z',
      relationship_tag: 'outside your network',
      ...(inspector
        ? {
            rank_position: 2,
            edge_strength: 0.04,
            weight_breakdown: WEIGHT_BREAKDOWN_STRANGER,
          }
        : {}),
    },
  ]

  const davePosts = [
    ...state.createdPosts.filter((p) => p.author_id === 'usr_dave_miller'),
    {
      id: 'post_dave_peer',
      author_id: 'usr_apex_ceo',
      author_name: 'Sandra Lin',
      author_title: 'CEO',
      author_company: 'Apex Cloud',
      author_certified_nepo: false,
      content: 'Excited for our Q3 SaaS Finance summit.',
      timestamp: '2026-04-01T10:00:00Z',
      relationship_tag: 'trusted colleague',
      ...(inspector
        ? {
            rank_position: 1,
            edge_strength: 0.77,
            weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
          }
        : {}),
    },
  ]

  const elenaPosts = [
    ...state.createdPosts.filter((p) => p.author_id === 'usr_elena_rostova'),
    {
      id: 'post_elena_1',
      author_id: 'usr_dave_miller',
      author_name: 'Dave Miller',
      author_title: 'VP Finance',
      author_company: 'Apex Cloud',
      author_certified_nepo: false,
      content: 'Heading to my fourth SaaS CFO conference this year. Wish my NDA let me share our roadmap.',
      timestamp: '2026-04-01T18:00:00Z',
      relationship_tag: 'conference overlap',
      ...(inspector
        ? {
            rank_position: 1,
            edge_strength: 0.32,
            weight_breakdown: WEIGHT_BREAKDOWN_STRANGER,
          }
        : {}),
    },
  ]

  const rotNudges =
    userId === 'usr_chloe_vance' && !state.priyaHealed
      ? [
          {
            edge_id: 'edge_priya',
            user_id: 'usr_priya_nair',
            name: 'Priya Nair',
            title: 'Product Manager',
            company: 'Meridian AI',
            prompt: "You haven't spoken to Priya since March.",
          },
        ]
      : []

  const posts =
    userId === 'usr_dave_miller'
      ? davePosts
      : userId === 'usr_elena_rostova'
        ? elenaPosts
        : chloePosts

  return {
    user_id: userId,
    posts,
    rot_nudges: rotNudges,
  }
}

function makeJobs(userId: string, inspector: boolean) {
  const jobs = [
    {
      id: 'job_stripe_1',
      title: 'Senior Product Engineer',
      company_id: 'cmp_stripe',
      company_name: 'Stripe',
      department: 'Engineering',
      team: 'Core Payments',
      level: 2,
      hiring_manager_id: 'usr_uncle_stripe',
      hiring_manager_name: 'Richard Vance',
      description: 'Build next-generation checkout and ledger APIs.',
      narration: '3 connections at Stripe. The VP owes you a favor. Your cousin in Design vouches for you.',
      ...(inspector
        ? {
            nepo_fit: 1.42,
            anchor_term: 0.91,
            sponsor_term: 0.51,
            anchor_user: {
              id: 'usr_uncle_stripe',
              name: 'Richard Vance',
              title: 'VP Engineering',
              edge_strength: 0.91,
              within_company_influence: 0.89,
            },
            sponsors: [
              {
                id: 'usr_cousin_design',
                name: 'Maya Vance',
                title: 'Staff Designer',
                edge_strength: 0.78,
                within_company_influence: 0.61,
              },
            ],
            org_distance: 0,
          }
        : {}),
    },
    {
      id: 'job_vanguard_1',
      title: 'Computational Biologist',
      company_id: 'cmp_vanguard',
      company_name: 'Vanguard Bio',
      department: 'R&D',
      team: 'Genomics',
      level: 2,
      hiring_manager_id: 'usr_vanguard_hm',
      hiring_manager_name: 'Dr. Aris Thorne',
      description: 'Develop protein folding pipelines.',
      narration: 'No one here knows you. Good luck with the portal.',
      ...(inspector
        ? {
            nepo_fit: 0.0,
            anchor_term: 0.0,
            sponsor_term: 0.0,
            anchor_user: null,
            sponsors: [],
            org_distance: null,
          }
        : {}),
    },
  ]

  return {
    user_id: userId,
    jobs,
  }
}

interface MockMessage {
  id: string
  sender_id: string
  sender_name: string
  recipient_id: string
  content: string
  timestamp: string
}

interface MockThread {
  edge_id: string
  owner_id: string
  partner_id: string
  partner_name: string
  partner_title: string
  partner_company: string | null
  relationship_label: string
  is_rotting: boolean
  is_verified_family: boolean
  edge_strength: number
  fam_factor: number
  messages: MockMessage[]
}

interface MockCreatedPost {
  id: string
  author_id: string
  author_name: string
  author_title: string
  author_company: string | null
  author_certified_nepo: boolean
  content: string
  timestamp: string
  relationship_tag: string
}

interface MockState {
  familyClaimStatus: 'unverified' | 'verified' | 'rejected'
  elenaElo: number
  daveElo: number
  approachedDave: boolean
  priyaHealed: boolean
  nextMessageSeq: number
  nextPostSeq: number
  createdPosts: MockCreatedPost[]
  threads: MockThread[]
  ledgerEntries: Array<{
    match_id: string
    timestamp: string
    operative_id: string
    executive_id: string
    outcome: 'attention_won' | 'rebuffed' | 'burned'
    k_used: number
    r_op_before: number
    r_op_after: number
    r_exec_before: number
    r_exec_after: number
    note: string
  }>
}

function createInitialMockState(): MockState {
  return {
    familyClaimStatus: 'unverified',
    elenaElo: 1642.0,
    daveElo: 1588.0,
    approachedDave: false,
    priyaHealed: false,
    nextMessageSeq: 1,
    nextPostSeq: 1,
    createdPosts: [],
    threads: [
      {
        edge_id: 'edge_priya',
        owner_id: 'usr_chloe_vance',
        partner_id: 'usr_priya_nair',
        partner_name: 'Priya Nair',
        partner_title: 'Product Manager',
        partner_company: 'Meridian AI',
        relationship_label: 'fading colleague',
        is_rotting: true,
        is_verified_family: false,
        edge_strength: 0.34,
        fam_factor: 1.0,
        messages: [
          {
            id: 'msg_priya_1',
            sender_id: 'usr_priya_nair',
            sender_name: 'Priya Nair',
            recipient_id: 'usr_chloe_vance',
            content: 'Let us catch up after the Q1 roadmap review!',
            timestamp: '2026-03-04T16:00:00Z',
          },
        ],
      },
      {
        edge_id: 'edge_uncle',
        owner_id: 'usr_chloe_vance',
        partner_id: 'usr_uncle_stripe',
        partner_name: 'Richard Vance',
        partner_title: 'VP Engineering',
        partner_company: 'Stripe',
        relationship_label: 'close family',
        is_rotting: false,
        is_verified_family: true,
        edge_strength: 0.91,
        fam_factor: 1.25,
        messages: [
          {
            id: 'msg_uncle_1',
            sender_id: 'usr_uncle_stripe',
            sender_name: 'Richard Vance',
            recipient_id: 'usr_chloe_vance',
            content: 'Dinner Sunday? Let us talk about the Stripe team.',
            timestamp: '2026-04-01T15:00:00Z',
          },
        ],
      },
    ],
    ledgerEntries: [
      {
        match_id: 'match_hist_001',
        timestamp: '2026-03-28T16:15:00Z',
        operative_id: 'usr_elena_rostova',
        executive_id: 'usr_exec_loomis',
        outcome: 'attention_won',
        k_used: 42.0,
        r_op_before: 1621.0,
        r_op_after: 1642.0,
        r_exec_before: 1605.0,
        r_exec_after: 1584.0,
        note: 'Coffee secured after FinTech panel.',
      },
    ],
  }
}

function makeProfile(userId: string, inspector: boolean, state: MockState) {
  if (userId === 'usr_elena_rostova') {
    return {
      id: 'usr_elena_rostova',
      name: 'Elena Rostova',
      title: 'Fractional SaaS CFO',
      company_id: null,
      company_name: null,
      certified_nepo: false,
      connections: [],
      pending_family_claims: [],
      ...(inspector
        ? {
            nepo_score: 41.2,
            global_rank: 19,
            within_company_influence: null,
          }
        : {}),
    }
  }

  if (userId === 'usr_dave_miller') {
    return {
      id: 'usr_dave_miller',
      name: 'Dave Miller',
      title: 'VP Finance',
      company_id: 'cmp_apex',
      company_name: 'Apex Cloud',
      certified_nepo: false,
      connections: [],
      pending_family_claims: [],
      ...(inspector
        ? {
            nepo_score: 68.9,
            global_rank: 8,
            within_company_influence: 0.74,
          }
        : {}),
    }
  }

  const connections: Array<Record<string, unknown>> = [
    {
      edge_id: 'edge_uncle',
      user_id: 'usr_uncle_stripe',
      name: 'Richard Vance',
      title: 'VP Engineering',
      company_name: 'Stripe',
      relationship_label: 'close family',
      family_status: 'verified',
      family_subtype: 'aunt_uncle',
      certified_nepo: true,
      is_rotting: false,
      ...(inspector
        ? {
            edge_strength: 0.91,
            fam_factor: 1.25,
            weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
          }
        : {}),
    },
  ]

  if (state.familyClaimStatus === 'verified') {
    connections.push({
      edge_id: 'edge_marcus_claim',
      user_id: 'usr_marcus_vance',
      name: 'Marcus Vance',
      title: 'Growth Lead',
      company_name: 'Loomis Capital',
      relationship_label: 'verified cousin',
      family_status: 'verified',
      family_subtype: 'first_cousin',
      certified_nepo: true,
      is_rotting: false,
      ...(inspector
        ? {
            edge_strength: 0.72,
            fam_factor: 1.125,
            weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
          }
        : {}),
    })
  }

  const pending_family_claims =
    state.familyClaimStatus === 'unverified'
      ? [
          {
            edge_id: 'edge_marcus_claim',
            claimant_id: 'usr_marcus_vance',
            claimant_name: 'Marcus Vance',
            claimant_title: 'Growth Lead',
            family_subtype: 'first_cousin',
            relationship_label: 'alleged cousin, unverified',
          },
        ]
      : []

  return {
    id: 'usr_chloe_vance',
    name: 'Chloe Vance',
    title: 'Associate Product Manager',
    company_id: 'cmp_meridian',
    company_name: 'Meridian AI',
    certified_nepo: true,
    connections,
    pending_family_claims,
    ...(inspector
      ? {
          nepo_score: 87.4,
          global_rank: 2,
          within_company_influence: 0.62,
        }
      : {}),
  }
}

const INSPECTOR_GRAPH_PAYLOAD = {
  focus_user_id: 'usr_chloe_vance',
  nodes: [
    {
      id: 'usr_chloe_vance',
      name: 'Chloe Vance',
      title: 'Associate Product Manager',
      company_id: 'cmp_meridian',
      company_name: 'Meridian AI',
      level: 2,
      certified_nepo: true,
      nepo_score: 87.4,
      global_rank: 2,
      is_operative: false,
      within_company_influence: 0.62,
      elo: null,
    },
    {
      id: 'usr_uncle_stripe',
      name: 'Richard Vance',
      title: 'VP Engineering',
      company_id: 'cmp_stripe',
      company_name: 'Stripe',
      level: 5,
      certified_nepo: true,
      nepo_score: 94.1,
      global_rank: 1,
      is_operative: false,
      within_company_influence: 0.89,
      elo: 1710.0,
    },
    {
      id: 'usr_dave_miller',
      name: 'Dave Miller',
      title: 'VP Finance',
      company_id: 'cmp_apex',
      company_name: 'Apex Cloud',
      level: 5,
      certified_nepo: false,
      nepo_score: 68.9,
      global_rank: 8,
      is_operative: false,
      within_company_influence: 0.74,
      elo: 1588.0,
    },
  ],
  edges: [
    {
      id: 'edge_uncle',
      source: 'usr_chloe_vance',
      target: 'usr_uncle_stripe',
      relationship_label: 'close family',
      family_status: 'verified',
      family_subtype: 'aunt_uncle',
      is_verified_family: true,
      is_unverified_family: false,
      is_divorced: false,
      is_rotting: false,
      silent_days: 4.0,
      fam_factor: 1.25,
      edge_strength: 0.91,
      weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
    },
    {
      id: 'edge_exec_bridge',
      source: 'usr_uncle_stripe',
      target: 'usr_dave_miller',
      relationship_label: 'conference acquaintance',
      family_status: 'none',
      family_subtype: null,
      is_verified_family: false,
      is_unverified_family: false,
      is_divorced: false,
      is_rotting: false,
      silent_days: 18.0,
      fam_factor: 1.0,
      edge_strength: 0.42,
      weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
    },
  ],
}

const INSPECTOR_PATH_PAYLOAD = {
  from_id: 'usr_chloe_vance',
  to_id: 'usr_dave_miller',
  hops: [
    {
      from_user_id: 'usr_chloe_vance',
      to_user_id: 'usr_uncle_stripe',
      from_name: 'Chloe Vance',
      to_name: 'Richard Vance',
      edge_id: 'edge_uncle',
      relationship_label: 'close family',
      weight: 0.91,
      fam_factor: 1.25,
      cost: 0.0943,
    },
    {
      from_user_id: 'usr_uncle_stripe',
      to_user_id: 'usr_dave_miller',
      from_name: 'Richard Vance',
      to_name: 'Dave Miller',
      edge_id: 'edge_exec_bridge',
      relationship_label: 'conference acquaintance',
      weight: 0.42,
      fam_factor: 1.0,
      cost: 0.8675,
    },
  ],
  total_cost: 0.9618,
  total_strength: 0.3822,
}

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function createFetchMock(state: MockState) {
  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const rawUrl = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url
    const url = new URL(rawUrl, 'http://localhost')
    const path = url.pathname
    const method = (init?.method ?? 'GET').toUpperCase()
    const inspParam = url.searchParams.get('inspector')
    const inspector = inspParam === '1' || inspParam === 'true'

    if (path === '/api/accounts' && method === 'GET') {
      return jsonResponse(inspector ? ACCOUNTS_INSPECTOR : ACCOUNTS_PUBLIC)
    }

    if (path === '/api/feed' && method === 'GET') {
      const userId = url.searchParams.get('user_id') ?? 'usr_chloe_vance'
      return jsonResponse(makeFeed(userId, inspector, state))
    }

    if (path === '/api/feed/posts' && method === 'POST') {
      const body = init?.body ? JSON.parse(String(init.body)) : {}
      const authorId: string = body.author_id ?? 'usr_chloe_vance'
      const account =
        ACCOUNTS_PUBLIC.accounts.find((a) => a.id === authorId) ?? ACCOUNTS_PUBLIC.accounts[0]
      const created: MockCreatedPost = {
        id: `post_live_${state.nextPostSeq++}`,
        author_id: account.id,
        author_name: account.name,
        author_title: account.title,
        author_company: account.company,
        author_certified_nepo: account.certified_nepo,
        content: String(body.content ?? ''),
        timestamp: '2026-04-02T15:00:00Z',
        relationship_tag: 'you',
      }
      state.createdPosts = [created, ...state.createdPosts]
      return jsonResponse(
        inspector
          ? {
              ...created,
              rank_position: 1,
              edge_strength: 1.0,
              weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
            }
          : created,
        201
      )
    }

    if (path === '/api/messages/threads' && method === 'GET') {
      const userId = url.searchParams.get('user_id') ?? 'usr_chloe_vance'
      const userThreads = state.threads
        .filter((t) => t.owner_id === userId)
        .map((t) => {
          const lastMsg = t.messages[t.messages.length - 1]
          return {
            edge_id: t.edge_id,
            partner_id: t.partner_id,
            partner_name: t.partner_name,
            partner_title: t.partner_title,
            partner_company: t.partner_company,
            relationship_label: t.relationship_label,
            last_message_preview: lastMsg?.content ?? '',
            last_message_at: lastMsg?.timestamp ?? null,
            message_count: t.messages.length,
            is_rotting: t.is_rotting,
            is_verified_family: t.is_verified_family,
            ...(inspector
              ? {
                  edge_strength: t.edge_strength,
                  fam_factor: t.fam_factor,
                  sentiment_polarity: 1.05,
                  formality_a_to_b: 0.25,
                  formality_b_to_a: 0.28,
                  reciprocity_ratio: 0.9,
                }
              : {}),
          }
        })
      return jsonResponse({ user_id: userId, threads: userThreads })
    }

    if (path.startsWith('/api/messages/threads/') && method === 'GET') {
      const edgeId = decodeURIComponent(path.replace('/api/messages/threads/', ''))
      const userId = url.searchParams.get('user_id') ?? 'usr_chloe_vance'
      const thread = state.threads.find((t) => t.edge_id === edgeId)
      if (!thread) {
        return jsonResponse({ detail: 'Thread not found' }, 404)
      }
      return jsonResponse({
        edge_id: thread.edge_id,
        user_id: userId,
        partner_id: thread.partner_id,
        partner_name: thread.partner_name,
        partner_title: thread.partner_title,
        partner_company: thread.partner_company,
        relationship_label: thread.relationship_label,
        is_rotting: thread.is_rotting,
        is_verified_family: thread.is_verified_family,
        messages: thread.messages,
        ...(inspector
          ? {
              edge_strength: thread.edge_strength,
              weight_breakdown: WEIGHT_BREAKDOWN_UNCLE,
            }
          : {}),
      })
    }

    if (path === '/api/messages/send' && method === 'POST') {
      const body = init?.body ? JSON.parse(String(init.body)) : {}
      const senderId: string = body.sender_id ?? 'usr_chloe_vance'
      const recipientId: string = body.recipient_id ?? 'usr_priya_nair'
      const content: string = String(body.content ?? '')
      const senderAccount = ACCOUNTS_PUBLIC.accounts.find((a) => a.id === senderId)
      let thread = state.threads.find(
        (t) => t.owner_id === senderId && t.partner_id === recipientId
      )
      if (!thread) {
        const partnerAccount = ACCOUNTS_PUBLIC.accounts.find((a) => a.id === recipientId)
        thread = {
          edge_id: `edge_new_${recipientId}`,
          owner_id: senderId,
          partner_id: recipientId,
          partner_name: partnerAccount?.name ?? recipientId,
          partner_title: partnerAccount?.title ?? 'Colleague',
          partner_company: partnerAccount?.company ?? null,
          relationship_label: 'new connection',
          is_rotting: false,
          is_verified_family: false,
          edge_strength: 0.25,
          fam_factor: 1.0,
          messages: [],
        }
        state.threads = [thread, ...state.threads]
      }
      const before = thread.edge_strength
      const newMessage: MockMessage = {
        id: `msg_live_${state.nextMessageSeq++}`,
        sender_id: senderId,
        sender_name: senderAccount?.name ?? senderId,
        recipient_id: recipientId,
        content,
        timestamp: '2026-04-02T15:10:00Z',
      }
      thread.messages = [...thread.messages, newMessage]
      thread.is_rotting = false
      thread.edge_strength = Math.min(1, Number((before + 0.14).toFixed(2)))
      if (recipientId === 'usr_priya_nair') {
        state.priyaHealed = true
      }
      return jsonResponse({
        edge_id: thread.edge_id,
        message: newMessage,
        is_rotting: false,
        ...(inspector
          ? {
              edge_strength_before: before,
              edge_strength_after: thread.edge_strength,
            }
          : {}),
      })
    }

    if (path === '/api/jobs' && method === 'GET') {
      const userId = url.searchParams.get('user_id') ?? 'usr_chloe_vance'
      return jsonResponse(makeJobs(userId, inspector))
    }

    if (path.startsWith('/api/profiles/') && method === 'GET') {
      const profileId = path.replace('/api/profiles/', '')
      return jsonResponse(makeProfile(profileId, inspector, state))
    }

    if (path === '/api/family/confirm' && method === 'POST') {
      const body = init?.body ? JSON.parse(String(init.body)) : {}
      state.familyClaimStatus = body.confirm ? 'verified' : 'rejected'
      const base = {
        edge_id: body.edge_id ?? 'edge_marcus_claim',
        user_id: body.user_id ?? 'usr_chloe_vance',
        family_status: state.familyClaimStatus,
        certified_nepo: true,
        relationship_label: body.confirm ? 'verified cousin' : 'rejected claim',
      }
      return jsonResponse(
        inspector
          ? {
              ...base,
              fam_factor_before: 1.0,
              fam_factor_after: body.confirm ? 1.125 : 1.0,
              nepo_score_before: 87.4,
              nepo_score_after: body.confirm ? 89.6 : 87.4,
              nepo_score_delta: body.confirm ? 2.2 : 0.0,
            }
          : base
      )
    }

    const makeHoneypotTargets = () => [
      {
        executive_id: 'usr_dave_miller',
        name: 'Dave Miller',
        title: 'VP Finance',
        company_id: 'cmp_apex',
        company_name: 'Apex Cloud',
        industry: 'Enterprise SaaS',
        prospect: 'promising',
        dossier_summary: 'High-value SaaS finance executive with porous OPSEC.',
        dossier_bullets: [
          'Attends 4 conferences a year',
          'Complained about his NDA on LinkedIn 3 times',
        ],
        ...(inspector
          ? {
              operative_elo: state.elenaElo,
              target_elo: state.daveElo,
              expected_win_prob: 0.577,
              k_stakes: 54.0,
              pairing_prob: 0.84,
              approach_difficulty_score: 0.28,
              industry_sim: 1.0,
            }
          : {}),
      },
      {
        executive_id: 'usr_exec_loomis',
        name: 'Victor Sterling',
        title: 'Managing Partner',
        company_id: 'cmp_loomis',
        company_name: 'Loomis Capital',
        industry: 'Venture / Finance',
        prospect: 'delicate',
        dossier_summary: 'Seasoned VC partner guarded by tight family referrals.',
        dossier_bullets: ['Speaks at fintech LP summits twice a year'],
        ...(inspector
          ? {
              operative_elo: state.elenaElo,
              target_elo: 1715.0,
              expected_win_prob: 0.396,
              k_stakes: 48.0,
              pairing_prob: 0.55,
              approach_difficulty_score: 0.62,
              industry_sim: 0.65,
            }
          : {}),
      },
    ]

    if (path === '/api/honeypot/targets' && method === 'GET') {
      const operativeId = url.searchParams.get('operative_id') ?? ''
      if (operativeId !== 'usr_elena_rostova') {
        return jsonResponse({ detail: 'User is not a honeypot operative.' }, 403)
      }
      return jsonResponse({
        operative_id: operativeId,
        targets: makeHoneypotTargets(),
      })
    }

    if (path.startsWith('/api/honeypot/target/') && method === 'GET') {
      const executiveId = decodeURIComponent(path.replace('/api/honeypot/target/', ''))
      const operativeId = url.searchParams.get('operative_id') ?? ''
      if (operativeId !== 'usr_elena_rostova') {
        return jsonResponse({ detail: 'User is not a honeypot operative.' }, 403)
      }
      const match = makeHoneypotTargets().find((t) => t.executive_id === executiveId)
      if (!match) {
        return jsonResponse({ detail: 'Target not eligible.' }, 404)
      }
      return jsonResponse(match)
    }

    if (path === '/api/honeypot/approach' && method === 'POST') {
      const body = init?.body ? JSON.parse(String(init.body)) : {}
      if (body.operative_id !== 'usr_elena_rostova') {
        return jsonResponse({ detail: 'User is not a honeypot operative.' }, 403)
      }
      state.approachedDave = true
      const executiveId: string = body.executive_id ?? 'usr_dave_miller'
      const rOpBefore = state.elenaElo
      const rExecBefore = state.daveElo
      const delta = 22.8
      state.elenaElo = Number((rOpBefore + delta).toFixed(1))
      state.daveElo = Number((rExecBefore - delta).toFixed(1))
      const entry = {
        match_id: 'match_live_002',
        timestamp: '2026-04-02T12:30:00Z',
        operative_id: body.operative_id,
        executive_id: executiveId,
        outcome: 'attention_won' as const,
        k_used: 54.0,
        r_op_before: rOpBefore,
        r_op_after: state.elenaElo,
        r_exec_before: rExecBefore,
        r_exec_after: state.daveElo,
        note: 'Replied in 4 minutes and suggested drinks.',
      }
      state.ledgerEntries = [entry, ...state.ledgerEntries]

      const edgeId = `edge_cover_${executiveId}`
      const openerText =
        typeof body.message === 'string' && body.message.trim()
          ? body.message.trim()
          : 'Hi Dave — would love to compare notes after the SaaS Finance conference.'
      const blendedMessages: MockMessage[] = [
        {
          id: `msg_cover_${state.nextMessageSeq++}`,
          sender_id: 'usr_elena_rostova',
          sender_name: 'Elena Rostova',
          recipient_id: executiveId,
          content: openerText,
          timestamp: '2026-04-02T12:26:00Z',
        },
        {
          id: `msg_cover_${state.nextMessageSeq++}`,
          sender_id: executiveId,
          sender_name: executiveId === 'usr_dave_miller' ? 'Dave Miller' : 'Victor Sterling',
          recipient_id: 'usr_elena_rostova',
          content:
            'Hey Elena, great connecting! Always happy to compare notes with another SaaS CFO — coffee Thursday?',
          timestamp: '2026-04-02T12:30:00Z',
        },
      ]
      const existingElenaThread = state.threads.find(
        (t) => t.owner_id === 'usr_elena_rostova' && t.partner_id === executiveId
      )
      if (existingElenaThread) {
        existingElenaThread.messages = [...existingElenaThread.messages, ...blendedMessages]
      } else {
        state.threads = [
          {
            edge_id: edgeId,
            owner_id: 'usr_elena_rostova',
            partner_id: executiveId,
            partner_name: executiveId === 'usr_dave_miller' ? 'Dave Miller' : 'Victor Sterling',
            partner_title: executiveId === 'usr_dave_miller' ? 'VP Finance' : 'Managing Partner',
            partner_company: executiveId === 'usr_dave_miller' ? 'Apex Cloud' : 'Loomis Capital',
            relationship_label: 'InMail · Fractional SaaS CFO',
            is_rotting: false,
            is_verified_family: false,
            edge_strength: 0.48,
            fam_factor: 1.0,
            messages: blendedMessages,
          },
          ...state.threads,
        ]
      }

      const base = {
        operative_id: body.operative_id,
        executive_id: executiveId,
        outcome: 'attention_won',
        outcome_text: 'He replied in 4 minutes and suggested drinks after the SaaS CFO summit.',
        edge_id: edgeId,
      }
      return jsonResponse(
        inspector
          ? {
              ...base,
              elo_delta_op: delta,
              elo_delta_exec: -delta,
              k_used: 54.0,
              operative_elo_after: state.elenaElo,
              executive_elo_after: state.daveElo,
              ledger_entry: entry,
            }
          : base
      )
    }

    if (path === '/api/inspector/graph' && method === 'GET') {
      return jsonResponse(INSPECTOR_GRAPH_PAYLOAD)
    }

    if (path === '/api/inspector/path' && method === 'GET') {
      const fromId = url.searchParams.get('from_id') ?? 'usr_chloe_vance'
      const toId = url.searchParams.get('to_id') ?? 'usr_dave_miller'
      return jsonResponse({
        ...INSPECTOR_PATH_PAYLOAD,
        from_id: fromId,
        to_id: toId,
      })
    }

    if (path === '/api/inspector/ledger' && method === 'GET') {
      return jsonResponse({
        entries: state.ledgerEntries,
        ratings: {
          usr_elena_rostova: state.elenaElo,
          usr_dave_miller: state.daveElo,
        },
      })
    }

    return jsonResponse({ detail: `Unhandled mock route: ${method} ${path}` }, 404)
  })
}

// ---------------------------------------------------------------------------
// UI Interaction Helpers
// ---------------------------------------------------------------------------

async function clickNavTab(user: ReturnType<typeof userEvent.setup>, label: RegExp) {
  const nav = screen.getByRole('navigation')
  const tab = within(nav).getByRole('button', { name: label })
  await user.click(tab)
}

async function switchPersona(
  user: ReturnType<typeof userEvent.setup>,
  personaName: 'Chloe Vance' | 'Elena Rostova' | 'Dave Miller'
) {
  const select = screen.getByRole('combobox', { name: /persona|account|user/i })
  const options = within(select).getAllByRole('option')
  const match = options.find((opt) => opt.textContent?.includes(personaName))
  if (!match) {
    throw new Error(`Persona option "${personaName}" not found in persona switcher`)
  }
  await user.selectOptions(select, (match as HTMLOptionElement).value)
}

function expectZeroScoresInPublicUI() {
  const bodyText = document.body.textContent ?? ''
  expect(bodyText).not.toMatch(/\bNepoScore\b/i)
  expect(bodyText).not.toMatch(/\bnepo_fit\b/i)
  expect(bodyText).not.toMatch(/w\(i,\s*j\)/i)
  expect(bodyText).not.toMatch(/\bOp Elo\b/i)
  expect(bodyText).not.toMatch(/\bTarget Elo\b/i)
  expect(bodyText).not.toMatch(/\bE_o\b/)
  expect(bodyText).not.toMatch(/\bK\s*=/)
  expect(bodyText).not.toMatch(/87\.4|1642|1588|1\.42|0\.91|0\.51/)
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe('NepoLink Frontend — Public Score-Free Mode & Inspector Mode', () => {
  let mockState: MockState
  let fetchMock: ReturnType<typeof createFetchMock>

  beforeEach(() => {
    window.history.replaceState(null, '', '/')
    mockState = createInitialMockState()
    fetchMock = createFetchMock(mockState)
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  describe('1. Score-Free Public Mode (Default)', () => {
    it('renders NepoLink navbar, Home/Jobs/Messaging/Profile tabs, persona switcher, and score-free footer', async () => {
      render(<App />)

      expect(screen.getByRole('heading', { name: 'NepoLink' })).toBeInTheDocument()
      expect(
        within(screen.getByRole('contentinfo')).getByText('There are no scores here. We would never.')
      ).toBeInTheDocument()

      const nav = screen.getByRole('navigation')
      expect(within(nav).getByRole('button', { name: /Home/i })).toBeInTheDocument()
      expect(within(nav).getByRole('button', { name: /Jobs/i })).toBeInTheDocument()
      expect(within(nav).getByRole('button', { name: /Messaging/i })).toBeInTheDocument()
      expect(within(nav).getByRole('button', { name: /Profile/i })).toBeInTheDocument()

      // Persona switcher includes all 3 hero personas
      const select = await screen.findByRole('combobox', { name: /persona|account|user/i })
      const optionText = select.textContent ?? ''
      expect(optionText).toContain('Chloe Vance')
      expect(optionText).toContain('Elena Rostova')
      expect(optionText).toContain('Dave Miller')
    })

    it('Chloe Vance: live Messaging opens a thread and sends a message cleanly in score-free mode', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)

      // Expand the persistent Messaging drawer and open Priya Nair's thread
      const drawer = screen.getByRole('complementary', { name: /Messaging drawer/i })
      const expandBtn = within(drawer).getByRole('button', { name: /Expand messaging/i })
      await user.click(expandBtn)

      const priyaThreadBtn = await within(drawer).findByRole('button', { name: /Priya Nair/i })
      await user.click(priyaThreadBtn)

      const chatWindow = await screen.findByRole('region', {
        name: /Conversation with Priya Nair/i,
      })
      await within(chatWindow).findByText(/Let us catch up after the Q1 roadmap review!/i)

      const composer = within(chatWindow).getByRole('textbox', { name: /Message Priya Nair/i })
      await user.type(composer, 'Coffee next Tuesday? Would love to catch up!')
      await user.click(within(chatWindow).getByRole('button', { name: /^Send$/i }))

      await waitFor(() => {
        const sendCall = fetchMock.mock.calls.find(([reqUrl, init]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return (
            u.includes('/api/messages/send') &&
            (init?.method ?? 'GET').toUpperCase() === 'POST'
          )
        })
        expect(sendCall).toBeDefined()
        const body = JSON.parse(String(sendCall![1]?.body))
        expect(body).toEqual({
          sender_id: 'usr_chloe_vance',
          recipient_id: 'usr_priya_nair',
          content: 'Coffee next Tuesday? Would love to catch up!',
        })
      })

      await within(chatWindow).findByText(/Coffee next Tuesday\? Would love to catch up!/i)
      expectZeroScoresInPublicUI()

      // Navigating to the full Messaging tab hides the floating MessagingDrawer
      await clickNavTab(user, /Messaging/i)
      expect(
        screen.queryByRole('complementary', { name: /Messaging drawer/i })
      ).not.toBeInTheDocument()
      await screen.findByRole('textbox', { name: /Write a message to/i })
      expectZeroScoresInPublicUI()
    })

    it('Chloe Vance: renders strength-ordered feed, Fading Ties card, and hides Honeypot tab', async () => {
      render(<App />)

      await screen.findByText(/Richard Vance/)
      expect(screen.getByText(/Brad Hustle/)).toBeInTheDocument()

      // Uncle's post (stronger relationship) appears before stranger's post
      const bodyText = document.body.textContent ?? ''
      expect(bodyText.indexOf('Richard Vance')).toBeLessThan(bodyText.indexOf('Brad Hustle'))

      // Right-rail Fading Ties card
      expect(screen.getByText(/Fading Ties/i)).toBeInTheDocument()
      expect(screen.getByText(/You haven't spoken to Priya since March/i)).toBeInTheDocument()

      // Honeypot tab must NOT be visible to Chloe
      const nav = screen.getByRole('navigation')
      expect(within(nav).queryByRole('button', { name: /Honeypot/i })).not.toBeInTheDocument()
      expect(screen.queryByText(/Honeypot/i)).not.toBeInTheDocument()

      expectZeroScoresInPublicUI()
    })

    it('Chloe Vance: Jobs tab ranks Stripe #1 with relationship narration, zero skills tags, and zero scores', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await clickNavTab(user, /Jobs/i)

      await screen.findByRole('heading', { name: /Senior Product Engineer/i })
      expect(
        screen.getAllByText(
          /3 connections at Stripe\. The VP owes you a favor\. Your cousin in Design vouches for you\./i
        ).length
      ).toBeGreaterThanOrEqual(1)
      expect(
        screen.getAllByText(/No one here knows you\. Good luck with the portal\./i).length
      ).toBeGreaterThanOrEqual(1)

      // Stripe ranks above Vanguard Bio
      const bodyText = document.body.textContent ?? ''
      expect(bodyText.indexOf('Stripe')).toBeLessThan(bodyText.indexOf('Vanguard Bio'))

      // Zero skills tags & zero scores
      expect(screen.queryByRole('heading', { name: /skills/i })).not.toBeInTheDocument()
      expect(screen.queryByText(/Required Skills/i)).not.toBeInTheDocument()
      expectZeroScoresInPublicUI()
    })

    it('Chloe Vance: Profile tab shows Certified Nepo, no Skills/Endorsements section, and interactive Confirm/Deny for alleged cousin', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await clickNavTab(user, /Profile/i)

      expect((await screen.findAllByText(/Certified Nepo/i)).length).toBeGreaterThanOrEqual(1)
      expect(screen.queryByRole('heading', { name: /skills/i })).not.toBeInTheDocument()
      expect(screen.queryByRole('heading', { name: /endorsements/i })).not.toBeInTheDocument()

      // Pending unverified claim from Marcus Vance
      expect(screen.getByText(/Marcus Vance/)).toBeInTheDocument()
      expect(screen.getByText(/alleged cousin, unverified/i)).toBeInTheDocument()

      const confirmBtn = screen.getByRole('button', { name: /^Confirm$/i })
      const denyBtn = screen.getByRole('button', { name: /^Deny$/i })
      expect(confirmBtn).toBeInTheDocument()
      expect(denyBtn).toBeInTheDocument()

      await user.click(confirmBtn)

      await waitFor(() => {
        const confirmCall = fetchMock.mock.calls.find(([reqUrl, init]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return u.includes('/api/family/confirm') && (init?.method ?? 'GET').toUpperCase() === 'POST'
        })
        expect(confirmCall).toBeDefined()
        const body = JSON.parse(String(confirmCall![1]?.body))
        expect(body).toEqual({
          user_id: 'usr_chloe_vance',
          edge_id: 'edge_marcus_claim',
          confirm: true,
        })
      })

      await waitFor(() => {
        expect(screen.queryByText(/alleged cousin, unverified/i)).not.toBeInTheDocument()
      })
      expectZeroScoresInPublicUI()
    })

    it('Chloe Vance: Profile Deny button rejects pending family claim without adding verified connection', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await clickNavTab(user, /Profile/i)

      await screen.findByText(/alleged cousin, unverified/i)
      await user.click(screen.getByRole('button', { name: /^Deny$/i }))

      await waitFor(() => {
        const denyCall = fetchMock.mock.calls.find(([reqUrl, init]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return u.includes('/api/family/confirm') && (init?.method ?? 'GET').toUpperCase() === 'POST'
        })
        expect(denyCall).toBeDefined()
        const body = JSON.parse(String(denyCall![1]?.body))
        expect(body).toEqual({
          user_id: 'usr_chloe_vance',
          edge_id: 'edge_marcus_claim',
          confirm: false,
        })
      })

      await waitFor(() => {
        expect(screen.queryByText(/alleged cousin, unverified/i)).not.toBeInTheDocument()
      })
      expect(screen.queryByText(/Marcus Vance/)).not.toBeInTheDocument()
      expectZeroScoresInPublicUI()
    })

    it('Elena Rostova: reveals Honeypot tab, displays Dave Miller dossier, and executes Approach without leaking Elo', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await switchPersona(user, 'Elena Rostova')

      const nav = screen.getByRole('navigation')
      const honeypotTab = await within(nav).findByRole('button', { name: /Honeypot/i })
      await user.click(honeypotTab)

      const main = screen.getByRole('main')
      await within(main).findByRole('heading', { name: /Dave Miller/i })
      expect(within(main).getAllByText(/VP Finance/).length).toBeGreaterThanOrEqual(1)
      expect(within(main).getAllByText(/Apex Cloud/).length).toBeGreaterThanOrEqual(1)
      expect(within(main).getByText(/attends 4 conferences a year/i)).toBeInTheDocument()
      expect(within(main).getByText(/NDA/i)).toBeInTheDocument()
      expect(within(main).getAllByText(/promising/i).length).toBeGreaterThanOrEqual(1)

      const approachBtn = screen.getByRole('button', { name: /^Approach$/i })
      const passBtn = screen.getByRole('button', { name: /^Pass$/i })
      expect(passBtn).toBeInTheDocument()

      await user.click(approachBtn)

      await waitFor(() => {
        const approachCall = fetchMock.mock.calls.find(([reqUrl, init]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return u.includes('/api/honeypot/approach') && (init?.method ?? 'GET').toUpperCase() === 'POST'
        })
        expect(approachCall).toBeDefined()
        const body = JSON.parse(String(approachCall![1]?.body))
        expect(body).toMatchObject({
          operative_id: 'usr_elena_rostova',
          executive_id: 'usr_dave_miller',
        })
        expect(typeof body.message).toBe('string')
        expect(body.message.length).toBeGreaterThan(10)
      })

      await screen.findByText(/InMail sent to Dave Miller\./i)
      expect(
        screen.queryByText(/He replied in 4 minutes and suggested drinks after the SaaS CFO summit\./i)
      ).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: /Open in Messaging/i })).toBeInTheDocument()
      expect(
        screen.getByText(/Switch to Dave Miller in the top bar to see his side of this conversation\./i)
      ).toBeInTheDocument()
      expect(screen.queryByText(/Match Ledger/i)).not.toBeInTheDocument()
      expectZeroScoresInPublicUI()
    })

    it('Elena Rostova: Pass button advances to the next suggested executive target without leaking Elo', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await switchPersona(user, 'Elena Rostova')

      const nav = screen.getByRole('navigation')
      await user.click(await within(nav).findByRole('button', { name: /Honeypot/i }))

      const main = screen.getByRole('main')
      await within(main).findByRole('heading', { name: /Dave Miller/i })
      expect(within(main).getByText(/Target 1 of 2/i)).toBeInTheDocument()

      await user.click(screen.getByRole('button', { name: /^Pass$/i }))

      await within(main).findByRole('heading', { name: /Victor Sterling/i })
      expect(within(main).getAllByText(/Managing Partner/).length).toBeGreaterThanOrEqual(1)
      expect(within(main).getAllByText(/delicate/i).length).toBeGreaterThanOrEqual(1)
      expect(within(main).getByText(/Target 2 of 2/i)).toBeInTheDocument()
      expectZeroScoresInPublicUI()
    })

    it('Elena Rostova viewing Dave Miller profile sees Premium Target Brief and can Approach, while Dave viewing his own profile sees zero espionage UI', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await switchPersona(user, 'Elena Rostova')

      // From Elena's Honeypot view, click View Full Profile to open Dave Miller's normal LinkedIn profile
      const nav = screen.getByRole('navigation')
      await user.click(await within(nav).findByRole('button', { name: /Honeypot/i }))
      const main = screen.getByRole('main')
      await within(main).findByRole('heading', { name: /Dave Miller/i })

      await user.click(within(main).getByRole('button', { name: /View Full Profile/i }))

      // Now on Dave Miller's normal ProfilePage with subtle Premium Target Brief below hero
      const brief = await within(main).findByRole('region', { name: /Premium Target Brief/i })
      expect(within(brief).getByText(/Premium Target Brief/i)).toBeInTheDocument()
      expect(within(brief).getByText(/attends 4 conferences a year/i)).toBeInTheDocument()
      expect(within(brief).getByText(/Promising/i)).toBeInTheDocument()
      expectZeroScoresInPublicUI()

      // Approach directly from Dave's normal LinkedIn profile
      await user.click(within(brief).getByRole('button', { name: /^Approach$/i }))

      await within(brief).findByText(/InMail sent to Dave Miller\./i)
      expect(
        within(brief).queryByText(
          /He replied in 4 minutes and suggested drinks after the SaaS CFO summit\./i
        )
      ).not.toBeInTheDocument()
      expect(within(brief).getByRole('button', { name: /Open in Messaging/i })).toBeInTheDocument()
      expectZeroScoresInPublicUI()

      // Switch to Dave Miller and view his own Profile: zero espionage UI & zero /api/honeypot/target calls for Dave
      fetchMock.mockClear()
      await switchPersona(user, 'Dave Miller')
      await clickNavTab(user, /Profile/i)

      await within(main).findByRole('heading', { name: /Dave Miller/i })
      expect(screen.queryByText(/Premium Target Brief/i)).not.toBeInTheDocument()
      expect(screen.queryByText(/attends 4 conferences a year/i)).not.toBeInTheDocument()
      expect(screen.queryByText(/Honeypot/i)).not.toBeInTheDocument()

      const targetCallsForDave = fetchMock.mock.calls.filter(([reqUrl]) => {
        const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
        return u.includes('/api/honeypot/target/')
      })
      expect(targetCallsForDave).toHaveLength(0)
      expectZeroScoresInPublicUI()
    })

    it('Dave Miller: hides Honeypot nav tab completely and exposes zero espionage UI even when switching from Elena on Honeypot', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      await switchPersona(user, 'Elena Rostova')
      const nav = screen.getByRole('navigation')
      await user.click(await within(nav).findByRole('button', { name: /Honeypot/i }))
      await screen.findByText(/attends 4 conferences a year/i)

      // Switch to Dave Miller
      await switchPersona(user, 'Dave Miller')

      await waitFor(() => {
        expect(within(nav).queryByRole('button', { name: /Honeypot/i })).not.toBeInTheDocument()
      })
      expect(screen.queryByText(/attends 4 conferences a year/i)).not.toBeInTheDocument()
      expect(screen.queryByText(/Honeypot/i)).not.toBeInTheDocument()
      expectZeroScoresInPublicUI()
    })
  })

  describe('2. Inspector Mode (?inspector=1 & Inspector Toggle)', () => {
    it('toggling Inspector Mode shows telemetry banner, syncs ?inspector=1, re-fetches with inspector=1, and exposes w(i,j), nepo_fit, and NepoScore', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      expect(screen.queryByText(/INSPECTOR MODE ACTIVE/i)).not.toBeInTheDocument()

      const toggleBtn = screen.getByRole('button', { name: /Inspector/i })
      await user.click(toggleBtn)

      // Banner + URL sync
      await screen.findByText(/INSPECTOR MODE ACTIVE/i)
      expect(window.location.search).toContain('inspector=1')

      // Re-fetched feed with inspector=1
      await waitFor(() => {
        const hasInspectorFeed = fetchMock.mock.calls.some(([reqUrl]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return u.includes('/api/feed') && (u.includes('inspector=1') || u.includes('inspector=true'))
        })
        expect(hasInspectorFeed).toBe(true)
      })

      // Feed: w(i,j) edge strength pill
      await screen.findByText(/w\(i,\s*j\)/i)
      expect(screen.getByText(/0\.91/)).toBeInTheDocument()

      // Jobs: nepo_fit pill (anchor + sponsors)
      await clickNavTab(user, /Jobs/i)
      expect((await screen.findAllByText(/nepo_fit/i)).length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText(/1\.42/).length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText(/anchor/i).length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText(/sponsors/i).length).toBeGreaterThanOrEqual(1)

      // Profile: NepoScore pill
      await clickNavTab(user, /Profile/i)
      expect((await screen.findAllByText(/NepoScore/i)).length).toBeGreaterThanOrEqual(1)
      expect(screen.getAllByText(/87\.4/).length).toBeGreaterThanOrEqual(1)
    })

    it('Honeypot in Inspector Mode (as Elena) reveals Op Elo, Target Elo, E_o, K, and the Match Ledger table', async () => {
      window.history.replaceState(null, '', '/?inspector=1')
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/INSPECTOR MODE ACTIVE/i)
      await switchPersona(user, 'Elena Rostova')

      const nav = screen.getByRole('navigation')
      await user.click(await within(nav).findByRole('button', { name: /Honeypot/i }))

      await screen.findByText(/Op Elo/i)
      expect(screen.getAllByText(/1642/).length).toBeGreaterThanOrEqual(1)
      expect(screen.getByText(/Target Elo/i)).toBeInTheDocument()
      expect(screen.getByText(/1588/)).toBeInTheDocument()
      expect(screen.getByText(/E_o/i)).toBeInTheDocument()
      expect(screen.getByText(/K\s*=\s*54/i)).toBeInTheDocument()

      // Match Ledger table
      const ledgerHeading = await screen.findByText(/Match Ledger/i)
      expect(ledgerHeading).toBeInTheDocument()
      const ledgerTable = screen.getByRole('table')
      expect(within(ledgerTable).getByText(/attention_won/i)).toBeInTheDocument()

      // Live Approach in Inspector Mode updates ledger and preserves outcome delta banner
      await user.click(screen.getByRole('button', { name: /^Approach$/i }))
      await screen.findByText(/InMail sent to Dave Miller\./i)
      expect(
        screen.queryByText(/He replied in 4 minutes and suggested drinks after the SaaS CFO summit\./i)
      ).not.toBeInTheDocument()
      expect(screen.getByText(/Op Δ \+22\.8/i)).toBeInTheDocument()
      await waitFor(() => {
        expect(within(screen.getByRole('table')).getByText(/match_live_002/)).toBeInTheDocument()
      })
    })

    it('Ctrl+Shift+I toggles Inspector Mode and expands 6-factor breakdown on Feed cards', async () => {
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/Richard Vance/)
      expect(screen.queryByText(/INSPECTOR MODE ACTIVE/i)).not.toBeInTheDocument()

      await user.keyboard('{Control>}{Shift>}i{/Shift}{/Control}')

      await screen.findByText(/INSPECTOR MODE ACTIVE/i)
      expect(window.location.search).toContain('inspector=1')

      const factorButtons = await screen.findAllByRole('button', { name: /6 factors/i })
      await user.click(factorButtons[0])
      expect(screen.getByText(/recency × sentiment × formality × reciprocity × age × fam/i)).toBeInTheDocument()
      expect(screen.getByText(/fam_factor:/i)).toBeInTheDocument()

      // Toggling off hides Inspector Mode cleanly
      await user.keyboard('{Control>}{Shift>}i{/Shift}{/Control}')
      await waitFor(() => {
        expect(screen.queryByText(/INSPECTOR MODE ACTIVE/i)).not.toBeInTheDocument()
      })
      expect(window.location.search).not.toContain('inspector=1')
    })

    it('Network Graph tab renders SVG d3-force graph and Path to Power selector calls /api/inspector/path with hop-by-hop math', async () => {
      window.history.replaceState(null, '', '/?inspector=1')
      const user = userEvent.setup()
      render(<App />)

      await screen.findByText(/INSPECTOR MODE ACTIVE/i)
      await clickNavTab(user, /Graph/i)

      // Graph API fetched and SVG rendered with nodes & edges
      await waitFor(() => {
        const graphCall = fetchMock.mock.calls.find(([reqUrl]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return u.includes('/api/inspector/graph')
        })
        expect(graphCall).toBeDefined()
      })

      const main = screen.getByRole('main')
      const svg = await within(main).findByRole('img', { name: /force graph/i })

      await waitFor(() => {
        expect(svg.querySelectorAll('circle').length).toBeGreaterThanOrEqual(3)
        expect(svg.querySelectorAll('line').length).toBeGreaterThanOrEqual(2)
      })

      // Path to Power target selector
      const pathSelect = screen.getByRole('combobox', { name: /Path to Power|target/i })
      const options = within(pathSelect).getAllByRole('option')
      const daveOption = options.find((opt) => opt.textContent?.includes('Dave Miller'))
      expect(daveOption).toBeDefined()

      await user.selectOptions(pathSelect, (daveOption as HTMLOptionElement).value)

      await waitFor(() => {
        const pathCall = fetchMock.mock.calls.find(([reqUrl]) => {
          const u = typeof reqUrl === 'string' ? reqUrl : reqUrl.toString()
          return (
            u.includes('/api/inspector/path') &&
            u.includes('from_id=usr_chloe_vance') &&
            u.includes('to_id=usr_dave_miller')
          )
        })
        expect(pathCall).toBeDefined()
      })

      // Displays hop-by-hop strength × fam_factor math
      await screen.findByText(/0\.91/)
      expect(screen.getByText(/1\.25/)).toBeInTheDocument()
      expect(screen.getByText(/0\.42/)).toBeInTheDocument()
      expect(screen.getByText(/×/)).toBeInTheDocument()
    })
  })
})
