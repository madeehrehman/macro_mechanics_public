"""
Run improved PPO training v2 with output redirection to prevent terminal memory issues.
"""

import sys
import subprocess
from datetime import datetime
from pathlib import Path

def main():
    """Run training with log redirection."""
    # Create log directory
    log_dir = Path("logs/ppo_improved_v2/training")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Create timestamped log file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"training_{timestamp}.log"
    
    print("=" * 70)
    print("RUNNING IMPROVED PPO TRAINING V2")
    print("=" * 70)
    print(f"\nTraining script: train_ppo_improved_v2.py")
    print(f"Log file: {log_file}")
    print(f"\nImprovements:")
    print("  - Adaptive reward shaping (penalty if >30%, bonus if <5%)")
    print("  - Multi-objective reward (70% portfolio + 20% diversity + 10% transitions)")
    print("  - Higher exploration (ent_coef: 0.08)")
    print("\nTraining will take ~30-35 minutes (500k timesteps)")
    print("Progress will be logged to the file above.")
    print("=" * 70)
    print()
    
    # Run training with output redirection
    try:
        with open(log_file, 'w', encoding='utf-8') as f:
            result = subprocess.run(
                [sys.executable, "train_ppo_improved_v2.py"],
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
            print(f"Check evaluation results in: data/rl_training/models/ppo_improved_v2/evaluation_results.json")
        else:
            print("\n[ERROR] Training failed. Check log file for details.")
            
    except Exception as e:
        print(f"\n[ERROR] Failed to run training: {e}")
        print(f"Check log file: {log_file}")

if __name__ == "__main__":
    main()

