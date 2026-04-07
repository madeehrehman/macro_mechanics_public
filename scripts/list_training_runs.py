#!/usr/bin/env python
"""
List and Compare Training Runs

A simple utility to view MLflow experiment runs from the command line.

Usage:
    python list_training_runs.py              # List recent runs
    python list_training_runs.py --compare    # Compare last 3 runs
    python list_training_runs.py --ui         # Launch MLflow UI
"""

import sys
sys.path.insert(0, "src")

import argparse
import subprocess
from datetime import datetime

from macro_mechanics.market_agent.tracking import MLflowExperimentTracker


def format_duration(start_time, end_time):
    """Format duration between two times."""
    if end_time is None:
        return "Running..."
    duration = end_time - start_time
    hours, remainder = divmod(int(duration.total_seconds()), 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    elif minutes > 0:
        return f"{minutes}m {seconds}s"
    else:
        return f"{seconds}s"


def list_runs(max_results: int = 10):
    """List recent training runs."""
    print("\n" + "=" * 80)
    print("RECENT TRAINING RUNS")
    print("=" * 80)
    
    runs = MLflowExperimentTracker.list_runs(max_results=max_results)
    
    if not runs:
        print("\nNo runs found. Start a training run with: python train_money_rotation.py")
        return
    
    for i, run in enumerate(runs):
        status_emoji = {
            "FINISHED": "✅",
            "FAILED": "❌",
            "RUNNING": "🔄",
            "KILLED": "⛔",
        }.get(run["status"], "❓")
        
        duration = format_duration(run["start_time"], run["end_time"])
        
        print(f"\n{i+1}. {status_emoji} {run['run_name']}")
        print(f"   ID: {run['run_id'][:8]}...")
        print(f"   Started: {run['start_time'].strftime('%Y-%m-%d %H:%M')}")
        print(f"   Duration: {duration}")
        print(f"   Status: {run['status']}")
        
        # Key metrics
        metrics = run.get("metrics", {})
        if metrics:
            reward = metrics.get("eval_mean_reward")
            entropy = metrics.get("eval_action_entropy")
            if reward is not None:
                print(f"   Reward: {reward:.2f}")
            if entropy is not None:
                print(f"   Entropy: {entropy:.2f}")
        
        # Key params
        params = run.get("params", {})
        if params:
            timesteps = params.get("total_timesteps")
            lr = params.get("learning_rate")
            if timesteps:
                print(f"   Timesteps: {timesteps}")
    
    print("\n" + "-" * 80)
    print("To view in browser: python list_training_runs.py --ui")
    print("To compare runs:    python list_training_runs.py --compare")


def compare_runs(n: int = 3):
    """Compare last N runs."""
    print("\n" + "=" * 80)
    print(f"COMPARING LAST {n} RUNS")
    print("=" * 80)
    
    runs = MLflowExperimentTracker.list_runs(max_results=n)
    
    if len(runs) < 2:
        print("\nNeed at least 2 runs to compare.")
        return
    
    run_ids = [r["run_id"] for r in runs]
    comparison = MLflowExperimentTracker.compare_runs(run_ids)
    
    # Print parameter differences
    print("\nPARAMETERS:")
    print("-" * 60)
    for param, values in comparison["params"].items():
        unique_values = set(values.values())
        if len(unique_values) > 1:  # Only show differing params
            print(f"  {param}:")
            for run_name, value in values.items():
                print(f"    {run_name}: {value}")
    
    # Print key metrics
    print("\nKEY METRICS:")
    print("-" * 60)
    key_metrics = ["eval_mean_reward", "eval_action_entropy", "termination_step"]
    for metric in key_metrics:
        if metric in comparison["metrics"]:
            print(f"  {metric}:")
            values = comparison["metrics"][metric]
            for run_name, value in values.items():
                print(f"    {run_name}: {value:.3f}")


def launch_ui():
    """Launch MLflow UI."""
    print("\n" + "=" * 80)
    print("LAUNCHING MLFLOW UI")
    print("=" * 80)
    print("\nOpening browser at http://127.0.0.1:5000")
    print("Press Ctrl+C to stop the server.\n")
    
    try:
        subprocess.run(
            ["mlflow", "ui", "--backend-store-uri", "file:./mlruns"],
            check=True,
        )
    except KeyboardInterrupt:
        print("\nMLflow UI stopped.")
    except FileNotFoundError:
        print("Error: MLflow not found. Install with: pip install mlflow")


def main():
    parser = argparse.ArgumentParser(description="List and compare training runs")
    parser.add_argument("--compare", action="store_true", help="Compare last N runs")
    parser.add_argument("-n", type=int, default=10, help="Number of runs to show/compare")
    parser.add_argument("--ui", action="store_true", help="Launch MLflow UI")
    args = parser.parse_args()
    
    if args.ui:
        launch_ui()
    elif args.compare:
        compare_runs(n=min(args.n, 5))
    else:
        list_runs(max_results=args.n)


if __name__ == "__main__":
    main()

