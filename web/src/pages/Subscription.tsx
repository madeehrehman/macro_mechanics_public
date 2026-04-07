import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'

interface SubscriptionInfo {
  tier: string
  status: string
  expires_at: string | null
  trial_ends_at: string | null
  is_trial: boolean
  days_remaining: number | null
  permissions: string[]
}

interface TierDetails {
  name: string
  display_name: string
  price: number | null
  features: string[]
  permissions: string[]
}

export default function Subscription() {
  const queryClient = useQueryClient()
  const [cancelReason, setCancelReason] = useState<string>('')
  const [showCancelConfirm, setShowCancelConfirm] = useState(false)

  // Fetch current subscription
  const { data: subscription, isLoading: subLoading } = useQuery<SubscriptionInfo>({
    queryKey: ['subscription', 'current'],
    queryFn: async () => {
      const response = await axios.get('/api/subscription/current')
      return response.data
    },
  })

  // Fetch available tiers
  const { data: tiers, isLoading: tiersLoading } = useQuery<TierDetails[]>({
    queryKey: ['subscription', 'tiers'],
    queryFn: async () => {
      const response = await axios.get('/api/subscription/tiers')
      return response.data
    },
  })

  // Upgrade mutation
  const upgradeMutation = useMutation({
    mutationFn: async (tier: string) => {
      const response = await axios.post('/api/subscription/upgrade', { tier })
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['subscription'] })
      queryClient.invalidateQueries({ queryKey: ['user'] })
    },
  })

  // Downgrade mutation
  const downgradeMutation = useMutation({
    mutationFn: async (tier: string) => {
      const response = await axios.post('/api/subscription/downgrade', { tier })
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['subscription'] })
      queryClient.invalidateQueries({ queryKey: ['user'] })
    },
  })

  // Cancel mutation
  const cancelMutation = useMutation({
    mutationFn: async (reason: string) => {
      const response = await axios.post('/api/subscription/cancel', { reason })
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['subscription'] })
      queryClient.invalidateQueries({ queryKey: ['user'] })
      setShowCancelConfirm(false)
      setCancelReason('')
    },
  })

  // Start trial mutation
  const trialMutation = useMutation({
    mutationFn: async () => {
      const response = await axios.post('/api/subscription/start-trial')
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['subscription'] })
      queryClient.invalidateQueries({ queryKey: ['user'] })
    },
  })

  const handleUpgrade = (tier: string) => {
    if (window.confirm(`Upgrade to ${tier} tier?`)) {
      upgradeMutation.mutate(tier)
    }
  }

  const handleDowngrade = (tier: string) => {
    if (window.confirm(`Downgrade to ${tier} tier?`)) {
      downgradeMutation.mutate(tier)
    }
  }

  const handleCancel = () => {
    if (cancelReason.trim() || window.confirm('Cancel subscription? You will retain access until your current billing period ends.')) {
      cancelMutation.mutate(cancelReason)
    }
  }

  const handleStartTrial = () => {
    if (window.confirm('Start a 14-day free trial? You can cancel anytime.')) {
      trialMutation.mutate()
    }
  }

  if (subLoading || tiersLoading) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500 mb-4"></div>
          <div className="text-slate-400 text-lg">Loading subscription information...</div>
        </div>
      </div>
    )
  }

  const currentTier = subscription?.tier || 'free'
  const tierHierarchy = ['free', 'intermediate', 'pro']
  const currentTierIndex = tierHierarchy.indexOf(currentTier)
  
  // Define tier features based on UI header button names
  const tierFeatures: Record<string, string[]> = {
    free: [
      'P A L S',
      'Wealth Dynamics',
    ],
    intermediate: [
      'P A L S',      
      'Yield Complex',      
      'Liquidity Dynamics',
      'Market Dynamics',
      'Wealth Dynamics',
    ],
    pro: [
      // All Intermediate features
      'P A L S',      
      'Yield Complex',
      'Liquidity Dynamics',
      'Market Dynamics',      
      'Wealth Dynamics',
      // Pro-only features
      'dabuntu Assistant',
      'dabuntu RL agent',
    ],
  }

  // Define tier prices (override API if needed)
  const tierPrices: Record<string, number | null> = {
    free: 0,
    intermediate: 11.69,
    pro: null, // Custom pricing - not yet available
  }

  // Always use our hardcoded tier structure (ignore API tier structure)
  // This ensures UI consistency regardless of backend tier naming
  const enhancedTiers = [
    {
      name: 'free',
      display_name: 'Free',
      price: tierPrices.free,
      features: tierFeatures.free,
      permissions: [],
    },
    {
      name: 'intermediate',
      display_name: 'Intermediate',
      price: tierPrices.intermediate,
      features: tierFeatures.intermediate,
      permissions: [],
    },
    {
      name: 'pro',
      display_name: 'Pro',
      price: tierPrices.pro,
      features: tierFeatures.pro,
      permissions: [],
    },
  ]

  const getStatusColor = (status: string) => {
    switch (status.toLowerCase()) {
      case 'active':
        return 'bg-green-500/20 text-green-400 border-green-500/50'
      case 'cancelled':
        return 'bg-orange-500/20 text-orange-400 border-orange-500/50'
      case 'expired':
        return 'bg-red-500/20 text-red-400 border-red-500/50'
      default:
        return 'bg-slate-500/20 text-slate-400 border-slate-500/50'
    }
  }

  const getTierColor = (tierName: string) => {
    const tier = tierName.toLowerCase()
    if (tier === 'pro') return 'from-purple-600 to-violet-600'
    if (tier === 'intermediate') return 'from-cyan-600 to-blue-600'
    return 'from-slate-600 to-slate-700'
  }


  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-4 md:py-6">
        {/* Header */}
        <div className="mb-4">
          <h1 className="text-2xl md:text-3xl font-bold mb-1">Subscription Plans</h1>
          <p className="text-slate-400 text-sm">Choose the plan that fits your needs</p>
        </div>

        {/* Payment Integration Notice - More Subtle */}
        <div className="mb-4 p-2.5 bg-amber-500/10 border border-amber-500/30 rounded-lg">
          <div className="flex items-start gap-2">
            <svg className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <div>
              <div className="text-amber-300 font-semibold text-sm mb-0.5">Payment Integration Coming Soon</div>
              <div className="text-amber-200/80 text-xs">
                Premium upgrades are temporarily unavailable while we integrate our payment system. Contact support for early access.
              </div>
            </div>
          </div>
        </div>

        {/* Current Subscription Status Card with Cancel Option */}
        <div className="bg-slate-900/80 rounded-xl border border-slate-800 p-4 md:p-5 mb-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg md:text-xl font-semibold">Your Current Plan</h2>
            <span className={`px-3 py-1.5 rounded-lg text-sm font-medium border ${getStatusColor(subscription?.status || 'active')}`}>
              {subscription?.status?.toUpperCase() || 'ACTIVE'}
            </span>
          </div>
          
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
            <div>
              <div className="text-xs text-slate-400 mb-1">Subscription Tier</div>
              <div className="flex items-center gap-2">
                <div className={`text-xl font-bold ${
                  currentTier === 'pro' ? 'text-purple-400' : 
                  currentTier === 'intermediate' ? 'text-cyan-400' : 
                  'text-slate-300'
                }`}>
                  {currentTier.charAt(0).toUpperCase() + currentTier.slice(1)}
                </div>
              </div>
            </div>
            
            {subscription?.is_trial && subscription?.trial_ends_at && (
              <div>
                <div className="text-xs text-slate-400 mb-1">Trial Ends</div>
                <div className="text-base font-semibold">
                  {new Date(subscription.trial_ends_at).toLocaleDateString('en-US', { 
                    year: 'numeric', 
                    month: 'long', 
                    day: 'numeric' 
                  })}
                </div>
                {subscription.days_remaining !== null && subscription.days_remaining > 0 && (
                  <div className="text-sm text-amber-400 mt-1">
                    {subscription.days_remaining} day{subscription.days_remaining !== 1 ? 's' : ''} remaining
                  </div>
                )}
              </div>
            )}
            
            {subscription?.expires_at && !subscription.is_trial && (
              <div>
                <div className="text-xs text-slate-400 mb-1">Subscription Expires</div>
                <div className="text-base font-semibold">
                  {new Date(subscription.expires_at).toLocaleDateString('en-US', { 
                    year: 'numeric', 
                    month: 'long', 
                    day: 'numeric' 
                  })}
                </div>
                {subscription.days_remaining !== null && subscription.days_remaining > 0 && (
                  <div className="text-sm text-slate-400 mt-1">
                    {subscription.days_remaining} day{subscription.days_remaining !== 1 ? 's' : ''} remaining
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Cancel Subscription Section */}
          {currentTier !== 'free' && subscription?.status !== 'cancelled' && (
            <div className="border-t border-slate-800 pt-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-base font-semibold">Cancel Subscription</h3>
              </div>
              {!showCancelConfirm ? (
                <div className="flex items-start gap-3">
                  <button
                    onClick={() => setShowCancelConfirm(true)}
                    className="px-4 py-2 bg-red-600/20 hover:bg-red-600/30 border border-red-500/50 text-red-400 rounded-lg font-medium text-sm transition-colors"
                  >
                    Cancel Subscription
                  </button>
                  <div className="flex-1">
                    <p className="text-xs text-slate-400">
                      You'll retain access to premium features until the end of your current billing period.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1.5">
                      Help us improve (optional)
                    </label>
                    <textarea
                      value={cancelReason}
                      onChange={(e) => setCancelReason(e.target.value)}
                      className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-lg text-slate-100 placeholder-slate-500 text-sm focus:outline-none focus:ring-2 focus:ring-cyan-500/50 focus:border-transparent"
                      rows={3}
                      placeholder="What could we have done better? Your feedback helps us improve..."
                    />
                  </div>
                  <div className="flex gap-2">
                    <button
                      onClick={handleCancel}
                      disabled={cancelMutation.isPending}
                      className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg font-medium text-sm transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {cancelMutation.isPending ? (
                        <span className="flex items-center gap-2">
                          <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                          Cancelling...
                        </span>
                      ) : (
                        'Confirm Cancellation'
                      )}
                    </button>
                    <button
                      onClick={() => {
                        setShowCancelConfirm(false)
                        setCancelReason('')
                      }}
                      className="px-4 py-2 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium text-sm transition-colors"
                    >
                      Keep Subscription
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Available Plans */}
        <div className="mb-4">
          <h2 className="text-xl font-semibold mb-3">Available Plans</h2>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {enhancedTiers.map((tier) => {
              const tierIndex = tierHierarchy.indexOf(tier.name.toLowerCase())
              const isCurrent = tier.name.toLowerCase() === currentTier
              const canUpgrade = tierIndex > currentTierIndex
              const isPro = tier.name.toLowerCase() === 'pro'
              const isIntermediate = tier.name.toLowerCase() === 'intermediate'

              return (
                <div
                  key={tier.name}
                  className={`relative bg-slate-900/80 rounded-xl border-2 p-4 md:p-5 transition-all flex flex-col ${
                    isCurrent 
                      ? isPro
                        ? 'border-purple-500/50 ring-2 ring-purple-500/20 shadow-lg shadow-purple-500/10'
                        : isIntermediate
                        ? 'border-cyan-500/50 ring-2 ring-cyan-500/20 shadow-lg shadow-cyan-500/10'
                        : 'border-slate-500/50 ring-2 ring-slate-500/20 shadow-lg shadow-slate-500/10'
                      : isPro && canUpgrade
                      ? 'border-slate-700 hover:border-purple-500/30'
                      : isIntermediate && canUpgrade
                      ? 'border-slate-700 hover:border-cyan-500/30'
                      : 'border-slate-800'
                  }`}
                >
                  {isCurrent && (
                    <div className="absolute -top-3 left-6">
                      <span className={`px-3 py-1 text-xs font-semibold rounded-full ${
                        isPro 
                          ? 'bg-purple-500 text-white'
                          : isIntermediate
                          ? 'bg-cyan-500 text-white'
                          : 'bg-slate-500 text-white'
                      }`}>
                        CURRENT PLAN
                      </span>
                    </div>
                  )}

                  <div className="mb-4">
                    <div className="mb-2">
                      <h3 className="text-xl font-bold capitalize">{tier.display_name}</h3>
                    </div>
                    <div className="flex items-baseline gap-2">
                      <span className="text-3xl font-bold">
                        {tier.price === null || tier.price === undefined ? 'Contact Us' : `$${tier.price}`}
                      </span>
                      {tier.price !== null && tier.price !== undefined && tier.price > 0 && (
                        <span className="text-slate-400">/month</span>
                      )}
                      {tier.price === 0 && (
                        <span className="text-slate-400">/month</span>
                      )}
                    </div>
                  </div>

                  <div className="space-y-2 mb-4 flex-1">
                    {tier.features.map((feature, idx) => (
                      <div key={idx} className="flex items-start gap-2">
                        <svg className="w-4 h-4 text-green-400 flex-shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                        </svg>
                        <span className="text-slate-300 text-sm">{feature}</span>
                      </div>
                    ))}
                  </div>

                  <div className="mt-auto">
                    {isCurrent ? (
                      <button
                        disabled
                        className="w-full px-4 py-2 bg-slate-800 text-slate-500 rounded-lg font-medium text-sm cursor-not-allowed"
                      >
                        Current Plan
                      </button>
                    ) : (isPro || isIntermediate) && currentTier === 'free' ? (
                      <div className="space-y-3">
                        <button
                          disabled
                          className={`w-full px-4 py-2 bg-gradient-to-r ${getTierColor(tier.name)} text-white rounded-lg font-semibold text-sm opacity-50 cursor-not-allowed flex items-center justify-center gap-2`}
                        >
                          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                          </svg>
                          Coming Soon
                        </button>
                        <p className="text-xs text-center text-slate-500">
                          Payment integration in progress
                        </p>
                      </div>
                    ) : tier.name.toLowerCase() === 'free' && (currentTier === 'intermediate' || currentTier === 'pro') ? (
                      <button
                        onClick={() => handleDowngrade(tier.name)}
                        disabled={downgradeMutation.isPending}
                        className="w-full px-4 py-2 bg-slate-700 hover:bg-slate-600 text-white rounded-lg font-medium text-sm transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                      >
                        {downgradeMutation.isPending ? (
                          <span className="flex items-center justify-center gap-2">
                            <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin"></div>
                            Downgrading...
                          </span>
                        ) : (
                          'Switch to Free'
                        )}
                      </button>
                    ) : null}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Success/Error Messages */}
        {(upgradeMutation.isSuccess || downgradeMutation.isSuccess || cancelMutation.isSuccess || trialMutation.isSuccess) && (
          <div className="mt-6 p-4 bg-green-500/20 border border-green-500/50 rounded-lg text-green-300 flex items-center gap-3">
            <svg className="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
            </svg>
            <div>
              {upgradeMutation.data?.message}
              {downgradeMutation.data?.message}
              {cancelMutation.data?.message}
              {trialMutation.data?.message}
            </div>
          </div>
        )}

        {(upgradeMutation.isError || downgradeMutation.isError || cancelMutation.isError || trialMutation.isError) && (
          <div className="mt-6 p-4 bg-red-500/20 border border-red-500/50 rounded-lg text-red-300 flex items-center gap-3">
            <svg className="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
            <div>
              {upgradeMutation.error && (upgradeMutation.error as any).response?.data?.detail}
              {downgradeMutation.error && (downgradeMutation.error as any).response?.data?.detail}
              {cancelMutation.error && (cancelMutation.error as any).response?.data?.detail}
              {trialMutation.error && (trialMutation.error as any).response?.data?.detail}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
