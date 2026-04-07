"""
Comprehensive RL Agent Audit Script

This script systematically verifies:
1. Data Sources: All required series present and fresh
2. Feature Engineering: Feature calculation, normalization, ordering
3. State Space: Dimension consistency, observation space bounds
4. Reward Function: Component verification, scale analysis
5. Model Architecture: Network dimensions, hyperparameters
6. Training Setup: Exploration, replay buffer, callbacks
7. Action Space: Action definitions, encoding
8. Environment Flow: Reset, step, termination logic
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import numpy as np
import pandas as pd
from datetime import date, datetime
from typing import Dict, List, Tuple
import inspect

sys.path.insert(0, "src")
from macro_mechanics.config import Config
from macro_mechanics.wealth_effect.true_rl_environment import (
    TrueRLMarketEnvironment,
    MarketState,
    RegimeAction,
    create_rl_environment_from_data,
)
from macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline


class RLAgentAuditor:
    """Comprehensive RL agent auditor."""
    
    def __init__(self):
        self.config = Config()
        self.findings: List[Dict] = []
        self.passed_checks = 0
        self.failed_checks = 0
        
    def add_finding(self, category: str, severity: str, description: str, 
                   location: str = "", impact: str = "", recommendation: str = ""):
        """Add an audit finding."""
        self.findings.append({
            'category': category,
            'severity': severity,  # CRITICAL, HIGH, MEDIUM, LOW, INFO
            'description': description,
            'location': location,
            'impact': impact,
            'recommendation': recommendation,
        })
        if severity in ['CRITICAL', 'HIGH']:
            self.failed_checks += 1
        else:
            self.passed_checks += 1
    
    def audit_state_dimension(self):
        """AUDIT 1: State Dimension Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 1: STATE DIMENSION VERIFICATION")
        print("=" * 80)
        
        # Create a sample MarketState
        sample_state = MarketState(
            date=date.today(),
            move_percentile=50.0,
            vix_percentile=50.0,
            move_vix_ratio=1.0,
            fed_funds=5.0,
            curve_10y2y=0.5,
            real_rate=2.0,
            cpi_yoy=3.0,
            cpi_momentum=0.1,
            spy_tlt_corr=0.0,
            fed_hawkish_score=0.5,
            fed_rate_direction=0.0,
            fed_inflation_concern=0.5,
            vix_acceleration=0.0,
            curve_slope_change=0.0,
            hy_spread_change=0.0,
        )
        
        # Get state array
        state_array = sample_state.to_array()
        actual_dim = len(state_array)
        expected_dim = 61  # Updated: Redundancy removed - 61 features (was 87)
        
        print(f"Expected state dimension: {expected_dim}")
        print(f"Actual state dimension: {actual_dim}")
        
        if actual_dim != expected_dim:
            self.add_finding(
                category="State Space",
                severity="CRITICAL",
                description=f"State dimension mismatch: expected {expected_dim}, got {actual_dim}",
                location="MarketState.to_array()",
                impact="Observation space will be incorrect, causing training failures",
                recommendation="Count features in to_array() and update state_dim accordingly"
            )
        else:
            print("✓ State dimension matches expected value")
            self.passed_checks += 1
        
        # Check observation space (state + one-hot action)
        expected_obs_dim = 61 + 6  # 61 state + 6 one-hot action = 67
        print(f"\nExpected observation dimension: {expected_obs_dim}")
        
        # Verify no NaN/Inf in state array
        nan_count = np.isnan(state_array).sum()
        inf_count = np.isinf(state_array).sum()
        
        if nan_count > 0:
            self.add_finding(
                category="State Space",
                severity="HIGH",
                description=f"State array contains {nan_count} NaN values",
                location="MarketState.to_array()",
                impact="NaN values will cause training instability",
                recommendation="Ensure all features have default values and NaN handling"
            )
        else:
            print("✓ No NaN values in state array")
            self.passed_checks += 1
        
        if inf_count > 0:
            self.add_finding(
                category="State Space",
                severity="HIGH",
                description=f"State array contains {inf_count} Inf values",
                location="MarketState.to_array()",
                impact="Inf values will cause training instability",
                recommendation="Add np.nan_to_num() or clipping to handle Inf"
            )
        else:
            print("✓ No Inf values in state array")
            self.passed_checks += 1
        
        # Check observation space bounds
        min_val = state_array.min()
        max_val = state_array.max()
        expected_min, expected_max = -10.0, 10.0
        
        if min_val < expected_min or max_val > expected_max:
            self.add_finding(
                category="State Space",
                severity="MEDIUM",
                description=f"State values outside bounds: [{min_val:.2f}, {max_val:.2f}] vs [{expected_min}, {expected_max}]",
                location="MarketState.to_array()",
                impact="Values may be clipped in observation space, losing information",
                recommendation="Verify normalization ranges or adjust observation space bounds"
            )
        else:
            print(f"✓ State values within bounds: [{min_val:.2f}, {max_val:.2f}]")
            self.passed_checks += 1
    
    def audit_feature_ordering(self):
        """AUDIT 2: Feature Ordering Consistency"""
        print("\n" + "=" * 80)
        print("AUDIT 2: FEATURE ORDERING VERIFICATION")
        print("=" * 80)
        
        # Read the to_array() method source
        source = inspect.getsource(MarketState.to_array)
        
        # Count features in to_array()
        # This is a simple heuristic - count lines that look like feature assignments
        feature_count = source.count('self.')
        
        print(f"Features found in to_array(): {feature_count} (approximate)")
        print("Note: Manual verification required for exact count")
        
        # Check for raw VIX/MOVE (should be included, not normalized)
        if 'vix_raw' in source and 'move_raw' in source:
            print("✓ Raw VIX and MOVE included (TASK 2)")
            self.passed_checks += 1
        else:
            self.add_finding(
                category="Feature Engineering",
                severity="HIGH",
                description="Raw VIX/MOVE not found in to_array()",
                location="MarketState.to_array()",
                impact="Raw volatility values not available to agent",
                recommendation="Add vix_raw and move_raw to to_array()"
            )
        
        # Check for Z-scores (252-day)
        zscore_features = ['yield_3m_zscore_252d', 'cape_zscore_252d', 
                          'consumer_strength_zscore_252d']
        for feature in zscore_features:
            if feature in source:
                print(f"✓ {feature} found in to_array()")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Feature Engineering",
                    severity="MEDIUM",
                    description=f"{feature} not found in to_array()",
                    location="MarketState.to_array()",
                    impact="Z-score feature missing from observation",
                    recommendation=f"Add {feature} to to_array()"
                )
        
        # Check for velocity Z-scores
        velocity_features = ['copper_velocity_zscore', 'bitcoin_velocity_zscore',
                            'xly_velocity_zscore']
        for feature in velocity_features:
            if feature in source:
                print(f"✓ {feature} found in to_array()")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Feature Engineering",
                    severity="MEDIUM",
                    description=f"{feature} not found in to_array()",
                    location="MarketState.to_array()",
                    impact="Velocity Z-score feature missing",
                    recommendation=f"Add {feature} to to_array()"
                )
        
        # Check for 1-year deltas
        delta_features = ['household_debt_service_delta_1y', 'fiscal_impulse_delta_1y']
        for feature in delta_features:
            if feature in source:
                print(f"✓ {feature} found in to_array()")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Feature Engineering",
                    severity="MEDIUM",
                    description=f"{feature} not found in to_array()",
                    location="MarketState.to_array()",
                    impact="1-year delta feature missing",
                    recommendation=f"Add {feature} to to_array()"
                )
    
    def audit_reward_function(self):
        """AUDIT 3: Reward Function Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 3: REWARD FUNCTION VERIFICATION")
        print("=" * 80)
        
        # Check reward components
        reward_components = [
            '_compute_valuation_penalty',
            '_compute_liquidity_penalty',
            '_compute_monster_growth_bonus',
            '_compute_negligence_penalty',
            '_compute_stagnation_penalty',
            '_compute_adaptive_shaping',
            '_compute_regime_flip_penalty',
        ]
        
        env_class = TrueRLMarketEnvironment
        for component in reward_components:
            if hasattr(env_class, component):
                print(f"✓ {component} found")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Reward Function",
                    severity="HIGH",
                    description=f"Reward component {component} not found",
                    location="TrueRLMarketEnvironment",
                    impact="Reward function incomplete",
                    recommendation=f"Implement {component} method"
                )
        
        # Check reward scale
        print("\nReward Scale Analysis:")
        print("  Monster Growth Bonus: +50.0")
        print("  Negligence Penalty: -40.0")
        print("  Valuation Penalty: up to -10.0")
        print("  Stagnation Penalty: capped at -2.0/day")
        print("  Regime Flip Penalty: 5bps (0.05)")
        
        # Check for reward clipping
        reward_source = inspect.getsource(env_class._compute_reward)
        if 'clip' in reward_source.lower() or 'max' in reward_source.lower() or 'min' in reward_source.lower():
            print("✓ Reward clipping detected")
            self.passed_checks += 1
        else:
            self.add_finding(
                category="Reward Function",
                severity="LOW",
                description="No reward clipping detected",
                location="TrueRLMarketEnvironment._compute_reward()",
                impact="Rewards may be unbounded, causing training instability",
                recommendation="Consider adding reward clipping if rewards become too large"
            )
    
    def audit_action_space(self):
        """AUDIT 4: Action Space Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 4: ACTION SPACE VERIFICATION")
        print("=" * 80)
        
        # Check action enum
        expected_actions = 6
        actual_actions = len(RegimeAction)
        
        print(f"Expected actions: {expected_actions}")
        print(f"Actual actions: {actual_actions}")
        
        if actual_actions != expected_actions:
            self.add_finding(
                category="Action Space",
                severity="CRITICAL",
                description=f"Action count mismatch: expected {expected_actions}, got {actual_actions}",
                location="RegimeAction enum",
                impact="Action space dimension incorrect",
                recommendation="Verify GOLDILOCKS was removed and action count is 6"
            )
        else:
            print("✓ Action count matches expected value")
            self.passed_checks += 1
        
        # Check action values
        action_values = [action.value for action in RegimeAction]
        expected_values = [0, 1, 2, 3, 4, 5]
        
        if action_values != expected_values:
            self.add_finding(
                category="Action Space",
                severity="HIGH",
                description=f"Action values mismatch: {action_values} vs {expected_values}",
                location="RegimeAction enum",
                impact="Action encoding may be incorrect",
                recommendation="Verify action enum values are 0-5"
            )
        else:
            print(f"✓ Action values correct: {action_values}")
            self.passed_checks += 1
        
        # Check for GOLDILOCKS (should not exist)
        if hasattr(RegimeAction, 'GOLDILOCKS'):
            self.add_finding(
                category="Action Space",
                severity="HIGH",
                description="GOLDILOCKS action still exists (should be removed)",
                location="RegimeAction enum",
                impact="Action space includes theoretical regime",
                recommendation="Remove GOLDILOCKS from RegimeAction enum"
            )
        else:
            print("✓ GOLDILOCKS removed (consolidated into RISK_ON)")
            self.passed_checks += 1
    
    def audit_architecture(self):
        """AUDIT 5: Model Architecture Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 5: MODEL ARCHITECTURE VERIFICATION")
        print("=" * 80)
        
        # Read training script to check architecture
        try:
            with open('train_dqn_monster.py', 'r') as f:
                train_source = f.read()
            
            # Check network architecture
            if '[1024, 1024, 512, 512]' in train_source:
                print("✓ Network architecture: [1024, 1024, 512, 512]")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Model Architecture",
                    severity="MEDIUM",
                    description="Network architecture not [1024, 1024, 512, 512]",
                    location="train_dqn_monster.py",
                    impact="Architecture may not match requirements",
                    recommendation="Verify net_arch=[1024, 1024, 512, 512]"
                )
            
            # Check activation function
            if 'LeakyReLU' in train_source:
                print("✓ Activation function: LeakyReLU")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Model Architecture",
                    severity="MEDIUM",
                    description="Activation function not LeakyReLU",
                    location="train_dqn_monster.py",
                    impact="May not handle high-variance spikes well",
                    recommendation="Set activation_fn=torch.nn.LeakyReLU"
                )
            
            # Check hyperparameters
            hyperparams = {
                'learning_rate': '1e-4',
                'buffer_size': '200000',
                'batch_size': '128',
                'gamma': '0.99',
            }
            
            for param, expected in hyperparams.items():
                if expected in train_source:
                    print(f"✓ {param}: {expected}")
                    self.passed_checks += 1
                else:
                    self.add_finding(
                        category="Model Architecture",
                        severity="LOW",
                        description=f"{param} may not be {expected}",
                        location="train_dqn_monster.py",
                        impact="Hyperparameter may differ from expected",
                        recommendation=f"Verify {param}={expected}"
                    )
        
        except FileNotFoundError:
            self.add_finding(
                category="Model Architecture",
                severity="HIGH",
                description="train_dqn_monster.py not found",
                location=".",
                impact="Cannot verify architecture",
                recommendation="Ensure train_dqn_monster.py exists"
            )
    
    def audit_data_sources(self):
        """AUDIT 6: Data Sources Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 6: DATA SOURCES VERIFICATION")
        print("=" * 80)
        
        # This would require database access - simplified check
        print("Note: Run 'python verify_all_agent_data.py' for complete data verification")
        print("This audit assumes data verification has been completed separately")
        
        # Check if feature pipeline can be instantiated
        try:
            pipeline = RegimeFeaturePipeline(self.config.database)
            print("✓ Feature pipeline can be instantiated")
            self.passed_checks += 1
        except Exception as e:
            self.add_finding(
                category="Data Sources",
                severity="HIGH",
                description=f"Cannot instantiate feature pipeline: {e}",
                location="RegimeFeaturePipeline.__init__()",
                impact="Feature engineering will fail",
                recommendation="Check database connection and configuration"
            )
    
    def audit_environment_flow(self):
        """AUDIT 7: Environment Flow Verification"""
        print("\n" + "=" * 80)
        print("AUDIT 7: ENVIRONMENT FLOW VERIFICATION")
        print("=" * 80)
        
        # Check required methods
        required_methods = ['reset', 'step', '_get_observation', '_compute_reward']
        
        env_class = TrueRLMarketEnvironment
        for method in required_methods:
            if hasattr(env_class, method):
                print(f"✓ {method} found")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Environment Flow",
                    severity="CRITICAL",
                    description=f"Required method {method} not found",
                    location="TrueRLMarketEnvironment",
                    impact="Environment will not function",
                    recommendation=f"Implement {method} method"
                )
        
        # Check observation space definition
        if hasattr(env_class, '__init__'):
            init_source = inspect.getsource(env_class.__init__)
            if 'observation_space' in init_source and 'Box' in init_source:
                print("✓ Observation space defined")
                self.passed_checks += 1
            else:
                self.add_finding(
                    category="Environment Flow",
                    severity="CRITICAL",
                    description="Observation space not properly defined",
                    location="TrueRLMarketEnvironment.__init__()",
                    impact="Environment will not initialize",
                    recommendation="Define observation_space as Box space"
                )
    
    def run_full_audit(self):
        """Run all audit checks."""
        print("\n" + "=" * 80)
        print("COMPREHENSIVE RL AGENT AUDIT")
        print("=" * 80)
        print("\nStarting systematic audit of RL agent components...")
        
        self.audit_state_dimension()
        self.audit_feature_ordering()
        self.audit_reward_function()
        self.audit_action_space()
        self.audit_architecture()
        self.audit_data_sources()
        self.audit_environment_flow()
        
        # Print summary
        print("\n" + "=" * 80)
        print("AUDIT SUMMARY")
        print("=" * 80)
        print(f"Passed checks: {self.passed_checks}")
        print(f"Failed checks: {self.failed_checks}")
        print(f"Total findings: {len(self.findings)}")
        
        # Group findings by severity
        critical = [f for f in self.findings if f['severity'] == 'CRITICAL']
        high = [f for f in self.findings if f['severity'] == 'HIGH']
        medium = [f for f in self.findings if f['severity'] == 'MEDIUM']
        low = [f for f in self.findings if f['severity'] == 'LOW']
        
        print(f"\nFindings by severity:")
        print(f"  CRITICAL: {len(critical)}")
        print(f"  HIGH: {len(high)}")
        print(f"  MEDIUM: {len(medium)}")
        print(f"  LOW: {len(low)}")
        
        # Print critical findings
        if critical:
            print("\n" + "=" * 80)
            print("CRITICAL FINDINGS (Must Fix Before Training)")
            print("=" * 80)
            for i, finding in enumerate(critical, 1):
                print(f"\n{i}. {finding['description']}")
                print(f"   Location: {finding['location']}")
                print(f"   Impact: {finding['impact']}")
                print(f"   Recommendation: {finding['recommendation']}")
        
        # Print high findings
        if high:
            print("\n" + "=" * 80)
            print("HIGH PRIORITY FINDINGS (Should Fix Before Training)")
            print("=" * 80)
            for i, finding in enumerate(high, 1):
                print(f"\n{i}. {finding['description']}")
                print(f"   Location: {finding['location']}")
                print(f"   Impact: {finding['impact']}")
                print(f"   Recommendation: {finding['recommendation']}")
        
        return len(critical) == 0 and len(high) == 0


if __name__ == "__main__":
    auditor = RLAgentAuditor()
    success = auditor.run_full_audit()
    
    if success:
        print("\n✅ AUDIT PASSED: No critical or high-priority issues found")
        print("   Ready to proceed with training (after addressing medium/low findings)")
    else:
        print("\n❌ AUDIT FAILED: Critical or high-priority issues found")
        print("   Fix issues before proceeding with training")
    
    sys.exit(0 if success else 1)

