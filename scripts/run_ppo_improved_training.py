"""
Run Improved PPO Training with Log Redirection

This script runs the improved training with all logs saved to files.
You can monitor progress by viewing the log file.
"""

import sys
import subprocess
from pathlib import Path
from datetime import datetime

def main():
    """Run training with log redirection."""
    # Create log directory
    log_dir = Path("logs/ppo_improved/training")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Create log file with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"training_{timestamp}.log"
    
    print("=" * 70)
    print("IMPROVED PPO TRAINING WITH LOG REDIRECTION")
    print("=" * 70)
    print(f"\nLog file: {log_file}")
    print("Press Ctrl+C to stop (logs will be preserved)")
    print("\nImprovements:")
    print("  - Increased exploration (ent_coef: 0.01 -> 0.05)")
    print("  - Reward shaping (diversity, crisis detection, rare regime bonuses)")
    print("  - Longer training (500k timesteps)")
    print("=" * 70)
    print()
    
    # Open log file for writing
    with open(log_file, 'w', encoding='utf-8') as log:
        # Write header
        log.write(f"Improved PPO Training Started: {datetime.now()}\n")
        log.write("=" * 70 + "\n")
        log.write("IMPROVEMENTS:\n")
        log.write("  1. Increased exploration (ent_coef: 0.01 -> 0.05)\n")
        log.write("  2. Reward shaping (diversity, crisis detection, rare regime bonuses)\n")
        log.write("  3. Longer training (500k timesteps)\n")
        log.write("=" * 70 + "\n\n")
        log.flush()
        
        # Run training script
        try:
            process = subprocess.Popen(
                [sys.executable, "train_ppo_improved.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,  # Line buffered
                universal_newlines=True,
            )
            
            # Stream output to log file
            for line in process.stdout:
                log.write(line)
                log.flush()
                # Print important lines to terminal
                if any(keyword in line.lower() for keyword in [
                    'training', 'evaluating', 'saving', 'complete', 
                    'reward', 'regime', 'error', 'warning', 'success'
                ]):
                    print(line, end='')
            
            # Wait for process to complete
            return_code = process.wait()
            
            log.write(f"\n\nTraining completed with return code: {return_code}\n")
            log.write(f"End time: {datetime.now()}\n")
            
            if return_code == 0:
                print(f"\n[SUCCESS] Training completed successfully!")
            else:
                print(f"\n[FAILED] Training failed with return code: {return_code}")
            
        except KeyboardInterrupt:
            print("\n\n[WARNING] Training interrupted by user")
            log.write("\n\nTraining interrupted by user\n")
            if 'process' in locals():
                process.terminate()
                process.wait()
        except Exception as e:
            print(f"\n[ERROR] Error: {e}")
            log.write(f"\n\nError: {e}\n")
            return 1
    
    print(f"\nLogs saved to: {log_file}")
    print(f"\nTo monitor progress in real-time:")
    print(f"  tail -f {log_file}")
    print(f"\nOr view tensorboard:")
    print(f"  tensorboard --logdir=logs/ppo_improved/tensorboard")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

