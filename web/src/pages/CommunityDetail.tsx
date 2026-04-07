import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'

interface Community {
  id: number
  name: string
  slug: string
  description: string | null
  visibility: string
  creator_id: number
  creator_username: string | null
  member_count: number
  active_user_threshold_reached: boolean
  is_active: boolean
  created_at: string
  updated_at: string
  current_leader: {
    user_id: number
    username: string | null
    term_start_date: string
    term_end_date: string
    vote_count: number
  } | null
  user_membership: {
    role: string
    joined_at: string
    last_active_at: string | null
    is_active: boolean
  } | null
}

interface Member {
  id: number
  user_id: number
  username: string | null
  role: string
  joined_at: string
  last_active_at: string | null
  is_active: boolean
}

interface ElectionStatus {
  community_id: number
  threshold_reached: boolean
  election_available: boolean
  current_leader: {
    user_id: number
    username: string | null
    term_start_date: string
    term_end_date: string
    vote_count: number
  } | null
  current_cycle_date: string | null
  has_user_voted: boolean
  user_vote?: {
    candidate_user_id: number
    voted_at: string
  }
}

export default function CommunityDetail() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { user, isAuthenticated } = useAuth()
  const queryClient = useQueryClient()
  const [activeTab, setActiveTab] = useState<'overview' | 'members' | 'election'>('overview')
  const [selectedCandidate, setSelectedCandidate] = useState<number | null>(null)
  const [reportReason, setReportReason] = useState('')
  const [showReportModal, setShowReportModal] = useState(false)
  const [reportUserId, setReportUserId] = useState<number | null>(null)

  const communityId = parseInt(id || '0', 10)

  // Fetch community details
  const { data: community, isLoading, error } = useQuery<Community>({
    queryKey: ['community', communityId],
    queryFn: async () => {
      const response = await axios.get(`/api/communities/${communityId}`)
      return response.data
    },
  })

  // Fetch members
  const { data: members } = useQuery<Member[]>({
    queryKey: ['community', communityId, 'members'],
    queryFn: async () => {
      const response = await axios.get(`/api/communities/${communityId}/members`)
      return response.data
    },
    enabled: !!community && activeTab === 'members',
  })

  // Fetch election status
  const { data: electionStatus } = useQuery<ElectionStatus>({
    queryKey: ['community', communityId, 'election'],
    queryFn: async () => {
      const response = await axios.get(`/api/communities/${communityId}/election`)
      return response.data
    },
    enabled: !!community && activeTab === 'election',
  })

  // Record activity on page view (member only)
  const activityMutation = useMutation({
    mutationFn: async () => {
      await axios.post(`/api/communities/${communityId}/activity`, {}, { params: { activity_type: 'page_view' } })
    },
  })

  // Join/Leave mutations
  const joinMutation = useMutation({
    mutationFn: async () => {
      const response = await axios.post(`/api/communities/${communityId}/join`)
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['community', communityId] })
      queryClient.invalidateQueries({ queryKey: ['communities'] })
      if (community?.user_membership) {
        activityMutation.mutate()
      }
    },
  })

  const leaveMutation = useMutation({
    mutationFn: async () => {
      const response = await axios.post(`/api/communities/${communityId}/leave`)
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['community', communityId] })
      queryClient.invalidateQueries({ queryKey: ['communities'] })
    },
  })

  // Vote mutation
  const voteMutation = useMutation({
    mutationFn: async (candidateUserId: number) => {
      const response = await axios.post(`/api/communities/${communityId}/vote`, {
        candidate_user_id: candidateUserId,
      })
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['community', communityId, 'election'] })
    },
  })

  // Report user mutation
  const reportMutation = useMutation({
    mutationFn: async (data: { reported_user_id: number; reason: string }) => {
      const response = await axios.post(`/api/communities/${communityId}/report`, data)
      return response.data
    },
    onSuccess: () => {
      setShowReportModal(false)
      setReportReason('')
      setReportUserId(null)
    },
  })

  // Record activity when user is a member
  useEffect(() => {
    if (community?.user_membership?.is_active) {
      activityMutation.mutate()
    }
  }, [community?.user_membership?.is_active])

  const isMember = community?.user_membership?.is_active
  const isAdmin = community?.user_membership?.role === 'admin'
  const isLeader = community?.user_membership?.role === 'leader'
  const canManage = isAdmin || isLeader || community?.creator_id === user?.id

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="text-slate-400">Loading community...</div>
      </div>
    )
  }

  if (error || !community) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="text-red-400">Community not found</div>
      </div>
    )
  }

  const handleJoin = () => {
    if (!isAuthenticated) {
      navigate('/login')
      return
    }
    joinMutation.mutate()
  }

  const handleLeave = () => {
    if (window.confirm('Are you sure you want to leave this community?')) {
      leaveMutation.mutate()
    }
  }

  const handleVote = () => {
    if (selectedCandidate && !voteMutation.isPending) {
      voteMutation.mutate(selectedCandidate)
      setSelectedCandidate(null)
    }
  }

  const handleReport = (userId: number) => {
    setReportUserId(userId)
    setShowReportModal(true)
  }

  const handleSubmitReport = () => {
    if (reportUserId && reportReason.trim()) {
      reportMutation.mutate({
        reported_user_id: reportUserId,
        reason: reportReason,
      })
    }
  }

  return (
    <div className="container mx-auto px-4 py-6 max-w-7xl">
      {/* Header */}
      <div className="mb-6">
        <button
          onClick={() => navigate('/communities')}
          className="text-slate-400 hover:text-slate-200 mb-4 text-sm"
        >
          ← Back to Communities
        </button>
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl md:text-3xl font-bold text-slate-100">{community.name}</h1>
              <span className={`px-2 py-1 text-xs rounded ${
                community.visibility === 'public' 
                  ? 'bg-green-600/20 text-green-400 border border-green-500/50' 
                  : 'bg-slate-700 text-slate-300 border border-slate-600'
              }`}>
                {community.visibility}
              </span>
              {community.active_user_threshold_reached && (
                <span className="px-2 py-1 text-xs rounded bg-purple-600/20 text-purple-400 border border-purple-500/50">
                  Elections Active
                </span>
              )}
            </div>
            {community.description && (
              <p className="text-slate-400 mb-4">{community.description}</p>
            )}
            <div className="flex items-center gap-4 text-sm text-slate-400">
              <span>{community.member_count} members</span>
              <span>Created by {community.creator_username || 'Unknown'}</span>
            </div>
          </div>
          {isAuthenticated && (
            <div>
              {isMember ? (
                <button
                  onClick={handleLeave}
                  disabled={leaveMutation.isPending}
                  className="px-4 py-2 bg-red-600/20 hover:bg-red-600/30 border border-red-500/50 text-red-400 rounded-lg font-medium transition-colors disabled:opacity-50"
                >
                  {leaveMutation.isPending ? 'Leaving...' : 'Leave Community'}
                </button>
              ) : (
                <button
                  onClick={handleJoin}
                  disabled={joinMutation.isPending}
                  className="px-4 py-2 bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg font-medium transition-colors disabled:opacity-50"
                >
                  {joinMutation.isPending ? 'Joining...' : 'Join Community'}
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="border-b border-slate-800 mb-6">
        <div className="flex gap-4">
          <button
            onClick={() => setActiveTab('overview')}
            className={`pb-3 px-2 font-medium transition-colors ${
              activeTab === 'overview'
                ? 'text-cyan-400 border-b-2 border-cyan-400'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Overview
          </button>
          <button
            onClick={() => setActiveTab('members')}
            className={`pb-3 px-2 font-medium transition-colors ${
              activeTab === 'members'
                ? 'text-cyan-400 border-b-2 border-cyan-400'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            Members ({members?.length || 0})
          </button>
          {community.active_user_threshold_reached && (
            <button
              onClick={() => setActiveTab('election')}
              className={`pb-3 px-2 font-medium transition-colors ${
                activeTab === 'election'
                  ? 'text-cyan-400 border-b-2 border-cyan-400'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Election
            </button>
          )}
        </div>
      </div>

      {/* Content */}
      {activeTab === 'overview' && (
        <div className="bg-slate-900/80 rounded-xl border border-slate-800 p-6">
          <h2 className="text-xl font-semibold text-slate-100 mb-4">About</h2>
          {community.description ? (
            <p className="text-slate-300">{community.description}</p>
          ) : (
            <p className="text-slate-400 italic">No description provided.</p>
          )}

          {community.current_leader && (
            <div className="mt-6 p-4 bg-slate-800/50 rounded-lg border border-slate-700">
              <h3 className="text-sm font-medium text-slate-400 mb-2">Current Leader</h3>
              <div className="text-slate-100">
                <div className="font-semibold">{community.current_leader.username || 'Unknown'}</div>
                <div className="text-sm text-slate-400 mt-1">
                  Term ends: {new Date(community.current_leader.term_end_date).toLocaleDateString()}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'members' && (
        <div className="bg-slate-900/80 rounded-xl border border-slate-800 p-6">
          <h2 className="text-xl font-semibold text-slate-100 mb-4">Members</h2>
          {members && members.length > 0 ? (
            <div className="space-y-3">
              {members.map((member) => (
                <div
                  key={member.id}
                  className="flex items-center justify-between p-4 bg-slate-800/50 rounded-lg border border-slate-700"
                >
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-full bg-slate-700 flex items-center justify-center text-slate-300 font-semibold">
                      {member.username?.charAt(0).toUpperCase() || 'U'}
                    </div>
                    <div>
                      <div className="text-slate-100 font-medium">{member.username || 'Unknown'}</div>
                      <div className="text-sm text-slate-400">
                        {member.role === 'admin' ? 'Admin' : member.role === 'leader' ? 'Leader' : 'Member'}
                        {member.user_id === community.creator_id && ' • Creator'}
                      </div>
                    </div>
                  </div>
                  {isLeader && member.role !== 'leader' && member.user_id !== community.creator_id && (
                    <button
                      onClick={() => handleReport(member.user_id)}
                      className="px-3 py-1 text-xs bg-red-600/20 hover:bg-red-600/30 border border-red-500/50 text-red-400 rounded transition-colors"
                    >
                      Report
                    </button>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="text-slate-400">No members found.</div>
          )}
        </div>
      )}

      {activeTab === 'election' && electionStatus && (
        <div className="space-y-6">
          {electionStatus.current_leader && (
            <div className="bg-slate-900/80 rounded-xl border border-slate-800 p-6">
              <h2 className="text-xl font-semibold text-slate-100 mb-4">Current Leader</h2>
              <div className="p-4 bg-slate-800/50 rounded-lg border border-slate-700">
                <div className="text-slate-100 font-semibold">{electionStatus.current_leader.username || 'Unknown'}</div>
                <div className="text-sm text-slate-400 mt-1">
                  Term ends: {new Date(electionStatus.current_leader.term_end_date).toLocaleDateString()}
                </div>
                <div className="text-sm text-slate-400">Votes received: {electionStatus.current_leader.vote_count}</div>
              </div>
            </div>
          )}

          {members && isMember && (
            <div className="bg-slate-900/80 rounded-xl border border-slate-800 p-6">
              <h2 className="text-xl font-semibold text-slate-100 mb-4">Cast Your Vote</h2>
              {electionStatus.has_user_voted ? (
                <div className="p-4 bg-green-600/20 border border-green-500/50 rounded-lg text-green-400">
                  You have already voted in this election cycle.
                  {electionStatus.user_vote && (
                    <div className="mt-2 text-sm">
                      Voted for: User ID {electionStatus.user_vote.candidate_user_id}
                    </div>
                  )}
                </div>
              ) : (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {members
                      .filter((m) => m.is_active && m.user_id !== user?.id)
                      .map((member) => (
                        <button
                          key={member.id}
                          onClick={() => setSelectedCandidate(member.user_id)}
                          className={`p-4 rounded-lg border transition-colors text-left ${
                            selectedCandidate === member.user_id
                              ? 'bg-cyan-600/20 border-cyan-500 text-slate-100'
                              : 'bg-slate-800/50 border-slate-700 text-slate-300 hover:border-slate-600'
                          }`}
                        >
                          <div className="font-medium">{member.username || 'Unknown'}</div>
                          <div className="text-sm text-slate-400 mt-1">{member.role}</div>
                        </button>
                      ))}
                  </div>
                  {selectedCandidate && (
                    <button
                      onClick={handleVote}
                      disabled={voteMutation.isPending}
                      className="w-full px-4 py-2 bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg font-medium transition-colors disabled:opacity-50"
                    >
                      {voteMutation.isPending ? 'Submitting vote...' : 'Submit Vote'}
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Report Modal */}
      {showReportModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-slate-900 rounded-xl border border-slate-800 p-6 max-w-md w-full">
            <h2 className="text-xl font-bold text-slate-100 mb-4">Report User</h2>
            <div className="mb-4">
              <label className="block text-sm font-medium text-slate-300 mb-2">Reason</label>
              <textarea
                value={reportReason}
                onChange={(e) => setReportReason(e.target.value)}
                className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-500/50"
                rows={4}
                placeholder="Please describe the issue..."
                required
              />
            </div>
            <div className="flex gap-3">
              <button
                onClick={handleSubmitReport}
                disabled={reportMutation.isPending || !reportReason.trim()}
                className="flex-1 px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg font-medium transition-colors disabled:opacity-50"
              >
                {reportMutation.isPending ? 'Reporting...' : 'Submit Report'}
              </button>
              <button
                onClick={() => {
                  setShowReportModal(false)
                  setReportReason('')
                  setReportUserId(null)
                }}
                className="px-4 py-2 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium transition-colors"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

