"""
Visualize RL Agent Training Process
Shows how the agent learned over time and what it predicted.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import date

# Configure matplotlib
plt.style.use('dark_background')
plt.rcParams['figure.figsize'] = (16, 12)
plt.rcParams['font.size'] = 10

def load_training_data():
    """Load all training artifacts."""
    base_path = Path("logs/money_rotation")
    model_path = Path("models/money_rotation")
    
    data = {}
    
    # Load evaluation history
    eval_path = base_path / "evaluations.npz"
    if eval_path.exists():
        npz = np.load(eval_path)
        data['eval_timesteps'] = npz['timesteps']
        data['eval_results'] = npz['results']
        data['eval_lengths'] = npz['ep_lengths']
    
    # Load learning history (may be truncated/corrupted)
    history_path = base_path / "learning_history.json"
    if history_path.exists():
        try:
            with open(history_path) as f:
                data['learning_history'] = json.load(f)
        except json.JSONDecodeError:
            print("⚠️ learning_history.json is corrupted/truncated - skipping")
            data['learning_history'] = []
    
    # Load termination report
    term_path = base_path / "termination_report.json"
    if term_path.exists():
        with open(term_path) as f:
            data['termination'] = json.load(f)
    
    # Load final evaluation
    eval_results_path = model_path / "evaluation_results.json"
    if eval_results_path.exists():
        with open(eval_results_path) as f:
            data['final_eval'] = json.load(f)
    
    return data

def plot_reward_progression(data):
    """Plot reward progression over training."""
    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    
    # 1. Mean reward over timesteps
    ax1 = axes[0, 0]
    timesteps = data['eval_timesteps']
    mean_rewards = [np.mean(r) for r in data['eval_results']]
    std_rewards = [np.std(r) for r in data['eval_results']]
    
    ax1.fill_between(timesteps, 
                     np.array(mean_rewards) - np.array(std_rewards),
                     np.array(mean_rewards) + np.array(std_rewards),
                     alpha=0.3, color='cyan')
    ax1.plot(timesteps, mean_rewards, 'cyan', linewidth=2, label='Mean Reward')
    ax1.axhline(y=0, color='red', linestyle='--', alpha=0.5, label='Break-even')
    ax1.set_xlabel('Training Steps')
    ax1.set_ylabel('Cumulative Reward')
    ax1.set_title('📈 Reward Progression (Validation Set)', fontsize=12, fontweight='bold')
    ax1.legend()
    ax1.grid(True, alpha=0.3)
    
    # Mark the breakthrough point
    breakthrough_idx = np.argmax(np.array(mean_rewards) > 5000)
    if breakthrough_idx > 0:
        ax1.axvline(x=timesteps[breakthrough_idx], color='lime', linestyle='--', alpha=0.7)
        ax1.annotate(f'Breakthrough\n@ {timesteps[breakthrough_idx]:,} steps', 
                     xy=(timesteps[breakthrough_idx], mean_rewards[breakthrough_idx]),
                     xytext=(20, 20), textcoords='offset points',
                     fontsize=9, color='lime',
                     arrowprops=dict(arrowstyle='->', color='lime'))
    
    # 2. Per-step reward from termination report
    ax2 = axes[0, 1]
    if 'termination' in data:
        reward_history = data['termination']['reward_history']
        steps_per_eval = 10000
        eval_steps = [(i+1) * steps_per_eval for i in range(len(reward_history))]
        
        # Color by phase: negative (learning) vs positive (converged)
        colors = ['red' if r < 0 else 'lime' for r in reward_history]
        ax2.bar(eval_steps, reward_history, color=colors, width=8000, alpha=0.7)
        ax2.axhline(y=0, color='white', linestyle='-', alpha=0.5)
        ax2.set_xlabel('Training Steps')
        ax2.set_ylabel('Per-Step Reward')
        ax2.set_title('⚡ Per-Step Reward (Early Stopping Metric)', fontsize=12, fontweight='bold')
        ax2.grid(True, alpha=0.3)
        
        # Annotate phases
        learning_end = next((i for i, r in enumerate(reward_history) if r > 0), len(reward_history))
        ax2.axvspan(0, learning_end * steps_per_eval, alpha=0.1, color='red', label='Exploration Phase')
        ax2.axvspan(learning_end * steps_per_eval, len(reward_history) * steps_per_eval, alpha=0.1, color='lime', label='Exploitation Phase')
        ax2.legend()
    
    # 3. Action dominance over time
    ax3 = axes[1, 0]
    if 'termination' in data:
        action_history = data['termination']['action_history']
        dominance = [a['max_pct'] * 100 for a in action_history]
        dominant_actions = [a['dominant'] for a in action_history]
        
        # Create color map for actions
        action_colors = {
            'GROWTH_RISK_ON': '#00ff00',
            'CYCLICAL_EXPANSION': '#00cc00',
            'DEFENSIVE_ROTATION': '#ffcc00',
            'INFLATION_TRADE': '#ff6600',
            'QUALITY_FLIGHT': '#6699ff',
            'RISK_APPETITE': '#ff00ff',
            'CRISIS_HEDGE': '#ff0000',
            'REDUCE_EXPOSURE': '#666666'
        }
        colors = [action_colors.get(a, 'white') for a in dominant_actions]
        
        steps_per_eval = 10000
        eval_steps = [(i+1) * steps_per_eval for i in range(len(dominance))]
        ax3.bar(eval_steps, dominance, color=colors, width=8000, alpha=0.8)
        ax3.axhline(y=80, color='red', linestyle='--', alpha=0.7, label='Collapse Threshold (80%)')
        ax3.axhline(y=50, color='yellow', linestyle='--', alpha=0.5, label='Dominance Threshold (50%)')
        ax3.set_xlabel('Training Steps')
        ax3.set_ylabel('Dominant Action %')
        ax3.set_title('🎯 Action Dominance (Policy Evolution)', fontsize=12, fontweight='bold')
        ax3.set_ylim(0, 100)
        ax3.legend()
        ax3.grid(True, alpha=0.3)
        
        # Add action name annotations for key transitions
        unique_actions = []
        last_action = None
        for i, action in enumerate(dominant_actions):
            if action != last_action:
                unique_actions.append((i, action))
                last_action = action
        
        for idx, action in unique_actions[:5]:  # Show first 5 transitions
            ax3.annotate(action.replace('_', '\n'), 
                        xy=(eval_steps[idx], dominance[idx]),
                        xytext=(0, 10), textcoords='offset points',
                        fontsize=7, ha='center', color=action_colors.get(action, 'white'))
    
    # 4. Episode length stability
    ax4 = axes[1, 1]
    mean_lengths = [np.mean(l) for l in data['eval_lengths']]
    ax4.plot(timesteps, mean_lengths, 'orange', linewidth=2)
    ax4.set_xlabel('Training Steps')
    ax4.set_ylabel('Episode Length (steps)')
    ax4.set_title('📊 Episode Length Stability', fontsize=12, fontweight='bold')
    ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('training_progress.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print("✅ Saved: training_progress.png")
    plt.show()

def plot_action_distribution_evolution(data):
    """Plot how action distribution evolved during training."""
    if 'learning_history' not in data:
        print("⚠️ No learning_history.json found")
        return
    
    history = data['learning_history']
    
    # Extract action frequencies over time
    action_names = ['GROWTH_RISK_ON', 'CYCLICAL_EXPANSION', 'DEFENSIVE_ROTATION', 
                    'INFLATION_TRADE', 'QUALITY_FLIGHT', 'RISK_APPETITE', 
                    'CRISIS_HEDGE', 'REDUCE_EXPOSURE']
    
    timesteps = [h['timestep'] for h in history]
    action_freqs = {name: [] for name in action_names}
    
    for h in history:
        for action in h['actions']:
            action_freqs[action['action']].append(action['freq'])
    
    # Create stacked area chart
    fig, ax = plt.subplots(figsize=(16, 8))
    
    # Colors for actions
    colors = ['#00ff00', '#00cc00', '#ffcc00', '#ff6600', '#6699ff', '#ff00ff', '#ff0000', '#666666']
    
    # Stack the areas
    ax.stackplot(timesteps, *[action_freqs[name] for name in action_names],
                 labels=action_names, colors=colors, alpha=0.8)
    
    ax.set_xlabel('Training Steps', fontsize=12)
    ax.set_ylabel('Action Distribution (%)', fontsize=12)
    ax.set_title('🔄 Action Distribution Evolution During Training', fontsize=14, fontweight='bold')
    ax.legend(loc='upper left', bbox_to_anchor=(1.02, 1), fontsize=9)
    ax.set_ylim(0, 100)
    ax.grid(True, alpha=0.3, axis='y')
    
    plt.tight_layout()
    plt.savefig('action_evolution.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print("✅ Saved: action_evolution.png")
    plt.show()

def plot_q_value_evolution(data):
    """Plot Q-value preferences over training."""
    if 'learning_history' not in data:
        print("⚠️ No learning_history.json found")
        return
    
    history = data['learning_history']
    
    # Extract Q-values over time (if available)
    q_data = [h for h in history if h.get('q_values')]
    if not q_data:
        print("⚠️ No Q-value data recorded")
        return
    
    action_names = list(q_data[0]['q_values'].keys())
    timesteps = [h['timestep'] for h in q_data]
    
    fig, ax = plt.subplots(figsize=(16, 8))
    
    colors = ['#00ff00', '#00cc00', '#ffcc00', '#ff6600', '#6699ff', '#ff00ff', '#ff0000', '#666666']
    
    for i, action in enumerate(action_names):
        q_values = [h['q_values'].get(action, 0) for h in q_data]
        ax.plot(timesteps, q_values, label=action, color=colors[i % len(colors)], linewidth=2)
    
    ax.set_xlabel('Training Steps', fontsize=12)
    ax.set_ylabel('Q-Value', fontsize=12)
    ax.set_title('🧠 Q-Value Evolution (Agent\'s Action Preferences)', fontsize=14, fontweight='bold')
    ax.legend(loc='upper left', bbox_to_anchor=(1.02, 1), fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.axhline(y=0, color='white', linestyle='--', alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('q_value_evolution.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print("✅ Saved: q_value_evolution.png")
    plt.show()

def plot_final_action_analysis(data):
    """Detailed analysis of final action distribution."""
    if 'final_eval' not in data:
        print("⚠️ No evaluation_results.json found")
        return
    
    final = data['final_eval']
    action_dist = final['action_distribution']
    
    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    
    # 1. Pie chart
    ax1 = axes[0]
    labels = list(action_dist.keys())
    values = list(action_dist.values())
    colors = ['#00ff00', '#00cc00', '#ffcc00', '#ff6600', '#6699ff', '#ff00ff', '#ff0000', '#666666']
    
    # Filter out zero values for cleaner pie
    non_zero = [(l, v, c) for l, v, c in zip(labels, values, colors) if v > 0]
    labels_nz, values_nz, colors_nz = zip(*non_zero) if non_zero else ([], [], [])
    
    wedges, texts, autotexts = ax1.pie(values_nz, labels=labels_nz, colors=colors_nz,
                                        autopct=lambda p: f'{p:.1f}%' if p > 2 else '',
                                        startangle=90, textprops={'fontsize': 9})
    ax1.set_title('🎯 Final Action Distribution', fontsize=12, fontweight='bold')
    
    # 2. Bar chart with counts
    ax2 = axes[1]
    y_pos = np.arange(len(labels))
    bars = ax2.barh(y_pos, values, color=colors, alpha=0.8)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(labels, fontsize=10)
    ax2.set_xlabel('Count')
    ax2.set_title('📊 Action Counts (10 Episodes)', fontsize=12, fontweight='bold')
    
    # Add value labels
    for bar, val in zip(bars, values):
        ax2.text(bar.get_width() + 10, bar.get_y() + bar.get_height()/2,
                f'{val}', va='center', fontsize=9, color='white')
    
    ax2.grid(True, alpha=0.3, axis='x')
    
    plt.tight_layout()
    plt.savefig('final_action_analysis.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print("✅ Saved: final_action_analysis.png")
    plt.show()

def plot_learning_phases(data):
    """Visualize the distinct learning phases."""
    if 'termination' not in data:
        print("⚠️ No termination_report.json found")
        return
    
    reward_history = data['termination']['reward_history']
    action_history = data['termination']['action_history']
    
    fig, ax = plt.subplots(figsize=(16, 6))
    
    steps_per_eval = 10000
    eval_steps = [(i+1) * steps_per_eval for i in range(len(reward_history))]
    
    # Find phase transitions
    # Phase 1: Exploration (negative rewards, unstable actions)
    # Phase 2: Discovery (reward crosses zero)
    # Phase 3: Exploitation (consistent positive rewards)
    
    exploration_end = next((i for i, r in enumerate(reward_history) if r > 0), len(reward_history))
    
    # Plot with phase coloring
    for i, (step, reward) in enumerate(zip(eval_steps, reward_history)):
        if i < exploration_end:
            color = 'red'
            phase = 'Exploration'
        else:
            color = 'lime'
            phase = 'Exploitation'
        ax.bar(step, reward, color=color, width=8000, alpha=0.7)
    
    # Add phase labels
    if exploration_end > 0:
        ax.axvspan(0, eval_steps[exploration_end-1], alpha=0.1, color='red')
        ax.text(eval_steps[exploration_end//2], max(reward_history)*0.9, 
                'PHASE 1: EXPLORATION\n(Learning from mistakes)', 
                ha='center', fontsize=11, color='red', fontweight='bold')
    
    ax.axvspan(eval_steps[exploration_end-1] if exploration_end > 0 else 0, 
               eval_steps[-1], alpha=0.1, color='lime')
    mid_exploit = (exploration_end + len(reward_history)) // 2
    ax.text(eval_steps[mid_exploit], max(reward_history)*0.9, 
            'PHASE 2: EXPLOITATION\n(Using learned policy)', 
            ha='center', fontsize=11, color='lime', fontweight='bold')
    
    ax.axhline(y=0, color='white', linestyle='-', linewidth=1)
    ax.set_xlabel('Training Steps', fontsize=12)
    ax.set_ylabel('Per-Step Reward', fontsize=12)
    ax.set_title('🚀 Learning Phases: How the Agent Learned', fontsize=14, fontweight='bold')
    ax.grid(True, alpha=0.3)
    
    # Add annotations for key moments
    best_idx = np.argmax(reward_history)
    ax.annotate(f'Best: {reward_history[best_idx]:.1f}', 
                xy=(eval_steps[best_idx], reward_history[best_idx]),
                xytext=(0, 20), textcoords='offset points',
                fontsize=10, color='yellow', fontweight='bold',
                arrowprops=dict(arrowstyle='->', color='yellow'))
    
    plt.tight_layout()
    plt.savefig('learning_phases.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    print("✅ Saved: learning_phases.png")
    plt.show()

def print_training_summary(data):
    """Print a comprehensive training summary."""
    print("\n" + "="*80)
    print("   📚 TRAINING SUMMARY REPORT")
    print("="*80)
    
    if 'termination' in data:
        term = data['termination']
        print(f"\n📌 Termination Reason: {term['reason']}")
        print(f"   Final Step: {term['details']['steps']:,}")
        print(f"   Final Reward: {term['details']['final_reward']:.2f}")
        print(f"   Best Reward: {term['details']['best_reward']:.2f}")
        print(f"   Reward Std: {term['details']['reward_std']:.2f}")
    
    if 'final_eval' in data:
        final = data['final_eval']
        print(f"\n📊 Final Evaluation (Validation Set):")
        print(f"   Mean Cumulative Reward: {final['mean_reward']:.2f}")
        print(f"   Std: {final['std_reward']:.2f}")
        print(f"   Action Entropy: {final['entropy']:.2f} (higher = more diverse)")
    
    if 'termination' in data:
        action_history = data['termination']['action_history']
        
        # Track action transitions
        print(f"\n🔄 Policy Evolution (Dominant Actions Over Time):")
        transitions = []
        last_action = None
        for i, ah in enumerate(action_history):
            if ah['dominant'] != last_action:
                transitions.append((i * 10000, ah['dominant'], ah['max_pct'] * 100))
                last_action = ah['dominant']
        
        for step, action, pct in transitions:
            print(f"   Step {step:>7,}: {action:<22} ({pct:.1f}%)")
    
    print("\n" + "="*80)
    print("   📈 KEY INSIGHTS")
    print("="*80)
    
    if 'termination' in data:
        reward_history = data['termination']['reward_history']
        
        # Find breakthrough moment
        exploration_end = next((i for i, r in enumerate(reward_history) if r > 0), None)
        if exploration_end:
            print(f"\n✅ Breakthrough at step {(exploration_end + 1) * 10000:,}")
            print(f"   Agent went from random exploration to profitable strategy")
        
        # Final phase analysis
        final_rewards = reward_history[-5:]
        avg_final = np.mean(final_rewards)
        std_final = np.std(final_rewards)
        print(f"\n📊 Final Phase Performance:")
        print(f"   Avg Reward: {avg_final:.2f} ± {std_final:.2f}")
        
        if std_final < 2:
            print(f"   ✅ Policy is STABLE (low variance)")
        elif std_final < 5:
            print(f"   ⚠️ Policy has MODERATE variance")
        else:
            print(f"   ❌ Policy is UNSTABLE (high variance)")
    
    print("\n" + "="*80)

def main():
    """Run all visualizations."""
    print("Loading training data...")
    data = load_training_data()
    
    if not data:
        print("❌ No training data found!")
        return
    
    print_training_summary(data)
    
    print("\nGenerating visualizations...")
    
    # Generate all plots
    plot_reward_progression(data)
    plot_action_distribution_evolution(data)
    plot_q_value_evolution(data)
    plot_final_action_analysis(data)
    plot_learning_phases(data)
    
    print("\n✅ All visualizations saved!")
    print("\nFiles created:")
    print("   - training_progress.png")
    print("   - action_evolution.png")
    print("   - q_value_evolution.png")
    print("   - final_action_analysis.png")
    print("   - learning_phases.png")

if __name__ == "__main__":
    main()

