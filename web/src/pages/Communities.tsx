import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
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

export default function Communities() {
  const { user, isAuthenticated } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [createForm, setCreateForm] = useState({ name: '', description: '', visibility: 'public' })

  // Fetch communities list
  const { data: communities, isLoading, error } = useQuery<Community[]>({
    queryKey: ['communities'],
    queryFn: async () => {
      const response = await axios.get('/api/communities')
      return response.data
    },
  })

  // Create community mutation
  const createMutation = useMutation({
    mutationFn: async (data: { name: string; description?: string; visibility: string }) => {
      const response = await axios.post('/api/communities', data)
      return response.data
    },
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['communities'] })
      setShowCreateModal(false)
      setCreateForm({ name: '', description: '', visibility: 'public' })
      navigate(`/communities/${data.id}`)
    },
  })

  // Join community mutation
  const joinMutation = useMutation({
    mutationFn: async (communityId: number) => {
      const response = await axios.post(`/api/communities/${communityId}/join`)
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['communities'] })
    },
  })

  const handleCreateCommunity = (e: React.FormEvent) => {
    e.preventDefault()
    if (!createForm.name.trim()) return
    createMutation.mutate(createForm)
  }

  const canCreateCommunity = isAuthenticated && (user?.subscription_tier === 'intermediate' || user?.subscription_tier === 'premium')

  if (isLoading) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="text-slate-400">Loading communities...</div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <div className="text-red-400">Error loading communities. Please try again.</div>
      </div>
    )
  }

  return (
    <div className="container mx-auto px-4 py-6 max-w-7xl">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl md:text-3xl font-bold text-slate-100 mb-2">Communities</h1>
          <p className="text-slate-400">Join discussions, share insights, and connect with other traders</p>
        </div>
        {canCreateCommunity && (
          <button
            onClick={() => setShowCreateModal(true)}
            className="px-4 py-2 bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg font-medium transition-colors"
          >
            Create Community
          </button>
        )}
      </div>

      {/* Create Community Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-slate-900 rounded-xl border border-slate-800 p-6 max-w-md w-full">
            <h2 className="text-xl font-bold text-slate-100 mb-4">Create Community</h2>
            <form onSubmit={handleCreateCommunity}>
              <div className="mb-4">
                <label className="block text-sm font-medium text-slate-300 mb-2">Community Name</label>
                <input
                  type="text"
                  value={createForm.name}
                  onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-500/50"
                  placeholder="e.g., Options Traders"
                  required
                  maxLength={100}
                />
              </div>
              <div className="mb-4">
                <label className="block text-sm font-medium text-slate-300 mb-2">Description (Optional)</label>
                <textarea
                  value={createForm.description}
                  onChange={(e) => setCreateForm({ ...createForm, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-500/50"
                  rows={3}
                  placeholder="What's this community about?"
                />
              </div>
              <div className="mb-6">
                <label className="block text-sm font-medium text-slate-300 mb-2">Visibility</label>
                <select
                  value={createForm.visibility}
                  onChange={(e) => setCreateForm({ ...createForm, visibility: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-slate-100 focus:outline-none focus:ring-2 focus:ring-cyan-500/50"
                >
                  <option value="public">Public - Anyone can join</option>
                  <option value="private">Private - Invite only</option>
                </select>
              </div>
              <div className="flex gap-3">
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="flex-1 px-4 py-2 bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {createMutation.isPending ? 'Creating...' : 'Create Community'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setShowCreateModal(false)
                    setCreateForm({ name: '', description: '', visibility: 'public' })
                  }}
                  className="px-4 py-2 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium transition-colors"
                >
                  Cancel
                </button>
              </div>
              {createMutation.error && (
                <div className="mt-3 text-sm text-red-400">
                  {createMutation.error instanceof Error ? createMutation.error.message : 'Failed to create community'}
                </div>
              )}
            </form>
          </div>
        </div>
      )}

      {/* Communities Grid */}
      {communities && communities.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {communities.map((community) => (
            <div
              key={community.id}
              className="bg-slate-900/80 rounded-xl border border-slate-800 p-5 hover:border-slate-700 transition-colors cursor-pointer"
              onClick={() => navigate(`/communities/${community.id}`)}
            >
              <div className="flex items-start justify-between mb-3">
                <h3 className="text-lg font-semibold text-slate-100">{community.name}</h3>
                <span className={`px-2 py-1 text-xs rounded ${
                  community.visibility === 'public' 
                    ? 'bg-green-600/20 text-green-400 border border-green-500/50' 
                    : 'bg-slate-700 text-slate-300 border border-slate-600'
                }`}>
                  {community.visibility}
                </span>
              </div>
              
              {community.description && (
                <p className="text-sm text-slate-400 mb-4 line-clamp-2">{community.description}</p>
              )}
              
              <div className="flex items-center justify-between text-sm text-slate-400">
                <div className="flex items-center gap-4">
                  <span>{community.member_count} member{community.member_count !== 1 ? 's' : ''}</span>
                  {community.active_user_threshold_reached && (
                    <span className="px-2 py-0.5 bg-purple-600/20 text-purple-400 border border-purple-500/50 rounded text-xs">
                      Elections Active
                    </span>
                  )}
                </div>
                {community.user_membership ? (
                  <span className="text-cyan-400">Member</span>
                ) : isAuthenticated ? (
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      joinMutation.mutate(community.id)
                    }}
                    disabled={joinMutation.isPending}
                    className="px-3 py-1 bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/50 text-cyan-400 rounded text-xs font-medium transition-colors disabled:opacity-50"
                  >
                    {joinMutation.isPending ? 'Joining...' : 'Join'}
                  </button>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="text-center py-12">
          <div className="text-slate-400 mb-4">No communities yet</div>
          {canCreateCommunity && (
            <button
              onClick={() => setShowCreateModal(true)}
              className="px-4 py-2 bg-cyan-600 hover:bg-cyan-700 text-white rounded-lg font-medium transition-colors"
            >
              Create the first community
            </button>
          )}
        </div>
      )}
    </div>
  )
}

