"""
Run crisis-aware PPO training with output redirection to prevent terminal memory issues.
"""

import sys
import subprocess
from datetime import datetime
from pathlib import Path

def main():
    """Run training with log redirection."""
    # Create log directory
    log_dir = Path("logs/ppo_crisis_aware/training")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Create timestamped log file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"training_{timestamp}.log"
    
    print("=" * 70)
    print("RUNNING CRISIS-AWARE PPO TRAINING")
    print("=" * 70)
    print(f"\nTraining script: train_ppo_crisis_aware.py")
    print(f"Log file: {log_file}")
    print(f"\nImprovements:")
    print("  - Environment hardening (Sharpe Ratio, regime flip penalty)")
    print("  - Stress testing curriculum (oversample crisis years)")
    print("  - High exploration (ent_coef=0.08 for rare regimes)")
    print("  - NO lookahead bias (observations = current data only)")
    print("\nTraining will take ~30-35 minutes (500k timesteps)")
    print("Progress will be logged to the file above.")
    print("=" * 70)
    print()
    
    # Run training with output redirection
    try:
        with open(log_file, 'w', encoding='utf-8') as f:
            result = subprocess.run(
                [sys.executable, "train_ppo_crisis_aware.py"],
                stdout=f,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace'
            )
        
        print(f"\nTraining completed with return code: {result.returncode}")
        print(f"Full log saved to: {log_file}")
        
        if result.returncode == 0:
            print("\n[SUCCESS] Training completed successfully!")
            print(f"Check evaluation results in: data/rl_training/models/ppo_crisis_aware/evaluation_results.json")
            print(f"Check regime entropy report in: data/rl_training/models/ppo_crisis_aware/regime_entropy_report.json")
        else:
            print("\n[ERROR] Training failed. Check log file for details.")
            
    except Exception as e:
        print(f"\n[ERROR] Failed to run training: {e}")
        print(f"Check log file: {log_file}")

if __name__ == "__main__":
    main()

