"""
Analyze Agent Predictions
Show what the agent predicted for each day in the validation set.
"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import date
from stable_baselines3 import DQN
from rich.console import Console
from rich.table import Table
from rich import box

# Import from the project
from src.macro_mechanics.wealth_effect.money_rotation_environment import (
    MoneyFlowAction, create_money_rotation_environment
)
from src.macro_mechanics.wealth_effect.regime_features import RegimeFeaturePipeline
from src.macro_mechanics.config import load_config

console = Console()

# Configure matplotlib
plt.style.use('dark_background')

def load_model_and_data():
    """Load the trained model and prepare validation data."""
    console.print("\n[bold cyan]Loading trained model...[/bold cyan]")
    
    # Load model
    model_path = Path("models/money_rotation/best/best_model.zip")
    if not model_path.exists():
        model_path = Path("models/money_rotation/final_model.zip")
    
    model = DQN.load(model_path)
    console.print(f"   Model loaded from: {model_path}")
    
    # Load data
    console.print("\n[bold cyan]Building feature matrix...[/bold cyan]")
    config = load_config()
    pipeline = RegimeFeaturePipeline(database_settings=config.database)
    df = pipeline.build_feature_matrix(start_date=date(2005, 1, 1))
    
    # Split to validation (2023+)
    val_start = pd.Timestamp(date(2023, 1, 1))
    val_df = df[df['date'] >= val_start].copy()
    console.print(f"   Validation set: {len(val_df)} days ({val_df['date'].min()} to {val_df['date'].max()})")
    
    return model, val_df

def run_inference(model, val_df, tx_cost=15):
    """Run the model on validation data and collect predictions."""
    console.print("\n[bold cyan]Running inference on validation set...[/bold cyan]")
    
    # Create environment
    env = create_money_rotation_environment(
        market_data=val_df,
        lookahead_days=5,
        transaction_cost_bps=tx_cost
    )
    
    predictions = []
    obs, info = env.reset()
    
    done = False
    step = 0
    
    while not done and step < len(val_df):
        # Get action from model
        action, _states = model.predict(obs, deterministic=True)
        action = int(action)
        
        # Get current state info
        try:
            current_date = val_df.iloc[step]['date']
            spy_return = val_df.iloc[step].get('spy_return', 0) * 100
            vix = val_df.iloc[step].get('vix', 0)
            yield_curve = val_df.iloc[step].get('yield_curve_10y2y', 0)
        except IndexError:
            break
        
        # Take action
        next_obs, reward, terminated, truncated, info = env.step(action)
        done = terminated or truncated
        
        predictions.append({
            'date': current_date,
            'action': MoneyFlowAction(action).name,
            'action_id': action,
            'reward': reward,
            'spy_return': spy_return,
            'vix': vix,
            'yield_curve': yield_curve,
        })
        
        obs = next_obs
        step += 1
    
    return pd.DataFrame(predictions)

def analyze_predictions(pred_df):
    """Analyze and visualize predictions."""
    console.print("\n[bold cyan]=" * 70)
    console.print("[bold yellow]   AGENT PREDICTION ANALYSIS[/bold yellow]")
    console.print("[bold cyan]=" * 70)
    
    # 1. Action distribution
    action_counts = pred_df['action'].value_counts()
    
    table = Table(title="Action Distribution", box=box.ROUNDED)
    table.add_column("Action", style="cyan")
    table.add_column("Count", justify="right")
    table.add_column("Percent", justify="right")
    table.add_column("Avg Reward", justify="right", style="green")
    
    for action in action_counts.index:
        count = action_counts[action]
        pct = count / len(pred_df) * 100
        avg_reward = pred_df[pred_df['action'] == action]['reward'].mean()
        
        reward_style = "green" if avg_reward > 0 else "red"
        table.add_row(
            action, 
            str(count), 
            f"{pct:.1f}%",
            f"[{reward_style}]{avg_reward:+.2f}[/{reward_style}]"
        )
    
    console.print(table)
    
    # 2. Total performance
    total_reward = pred_df['reward'].sum()
    avg_reward = pred_df['reward'].mean()
    
    console.print(f"\n[bold]Total Cumulative Reward:[/bold] {total_reward:+,.2f}")
    console.print(f"[bold]Average Per-Step Reward:[/bold] {avg_reward:+.2f}")
    
    # 3. Action vs Market Conditions
    console.print("\n[bold cyan]Action Selection by Market Conditions:[/bold cyan]")
    
    # Group by VIX levels
    pred_df['vix_regime'] = pd.cut(pred_df['vix'], 
                                    bins=[0, 15, 20, 30, 100], 
                                    labels=['Low (<15)', 'Normal (15-20)', 'Elevated (20-30)', 'High (>30)'])
    
    vix_actions = pred_df.groupby('vix_regime')['action'].apply(lambda x: x.mode()[0] if len(x) > 0 else 'N/A')
    
    table2 = Table(title="Dominant Action by VIX Level", box=box.ROUNDED)
    table2.add_column("VIX Level", style="cyan")
    table2.add_column("Dominant Action", style="yellow")
    table2.add_column("Count", justify="right")
    
    for vix_level in ['Low (<15)', 'Normal (15-20)', 'Elevated (20-30)', 'High (>30)']:
        if vix_level in vix_actions.index:
            count = len(pred_df[pred_df['vix_regime'] == vix_level])
            table2.add_row(vix_level, vix_actions[vix_level], str(count))
    
    console.print(table2)
    
    # 4. Show sample predictions
    console.print("\n[bold cyan]Sample Predictions (Last 20 Days):[/bold cyan]")
    
    table3 = Table(box=box.SIMPLE)
    table3.add_column("Date", style="dim")
    table3.add_column("Action", style="cyan")
    table3.add_column("SPY %", justify="right")
    table3.add_column("VIX", justify="right")
    table3.add_column("Reward", justify="right")
    
    for _, row in pred_df.tail(20).iterrows():
        spy_style = "green" if row['spy_return'] > 0 else "red"
        reward_style = "green" if row['reward'] > 0 else "red"
        
        table3.add_row(
            str(row['date'])[:10],
            row['action'].replace('_', ' '),
            f"[{spy_style}]{row['spy_return']:+.2f}%[/{spy_style}]",
            f"{row['vix']:.1f}",
            f"[{reward_style}]{row['reward']:+.1f}[/{reward_style}]"
        )
    
    console.print(table3)
    
    return pred_df

def plot_predictions(pred_df):
    """Create visualizations of predictions."""
    fig, axes = plt.subplots(3, 1, figsize=(16, 12))
    
    # Convert dates
    pred_df['date'] = pd.to_datetime(pred_df['date'])
    
    # 1. Actions over time
    ax1 = axes[0]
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
    
    for action in pred_df['action'].unique():
        mask = pred_df['action'] == action
        ax1.scatter(pred_df.loc[mask, 'date'], 
                   pred_df.loc[mask, 'action_id'], 
                   c=action_colors.get(action, 'white'),
                   label=action, s=20, alpha=0.7)
    
    ax1.set_ylabel('Action ID')
    ax1.set_title('Agent Actions Over Time (Validation Set)', fontsize=12, fontweight='bold')
    ax1.legend(loc='upper left', bbox_to_anchor=(1.02, 1), fontsize=8)
    ax1.grid(True, alpha=0.3)
    
    # 2. Cumulative reward
    ax2 = axes[1]
    cumulative_reward = pred_df['reward'].cumsum()
    ax2.fill_between(pred_df['date'], 0, cumulative_reward, 
                     where=cumulative_reward >= 0, color='lime', alpha=0.5)
    ax2.fill_between(pred_df['date'], 0, cumulative_reward, 
                     where=cumulative_reward < 0, color='red', alpha=0.5)
    ax2.plot(pred_df['date'], cumulative_reward, 'white', linewidth=1)
    ax2.axhline(y=0, color='white', linestyle='--', alpha=0.5)
    ax2.set_ylabel('Cumulative Reward')
    ax2.set_title('Cumulative Reward Over Validation Period', fontsize=12, fontweight='bold')
    ax2.grid(True, alpha=0.3)
    
    # 3. Reward per action
    ax3 = axes[2]
    action_rewards = pred_df.groupby('action')['reward'].agg(['mean', 'std', 'sum'])
    action_rewards = action_rewards.sort_values('sum', ascending=True)
    
    colors = [action_colors.get(a, 'white') for a in action_rewards.index]
    bars = ax3.barh(range(len(action_rewards)), action_rewards['sum'], color=colors, alpha=0.8)
    ax3.set_yticks(range(len(action_rewards)))
    ax3.set_yticklabels(action_rewards.index)
    ax3.set_xlabel('Total Reward Contribution')
    ax3.set_title('Total Reward by Action Type', fontsize=12, fontweight='bold')
    ax3.axvline(x=0, color='white', linestyle='-', alpha=0.5)
    ax3.grid(True, alpha=0.3, axis='x')
    
    # Add value labels
    for bar, val in zip(bars, action_rewards['sum']):
        x_pos = bar.get_width() + 20 if bar.get_width() >= 0 else bar.get_width() - 100
        ax3.text(x_pos, bar.get_y() + bar.get_height()/2,
                f'{val:,.0f}', va='center', fontsize=9, color='white')
    
    plt.tight_layout()
    plt.savefig('agent_predictions.png', dpi=150, bbox_inches='tight', facecolor='#1a1a2e')
    console.print("\n[green]Saved: agent_predictions.png[/green]")
    plt.show()

def main():
    """Run the analysis."""
    model, val_df = load_model_and_data()
    pred_df = run_inference(model, val_df)
    pred_df = analyze_predictions(pred_df)
    plot_predictions(pred_df)
    
    # Save predictions to CSV
    pred_df.to_csv('agent_predictions.csv', index=False)
    console.print("\n[green]Saved: agent_predictions.csv[/green]")

if __name__ == "__main__":
    main()

