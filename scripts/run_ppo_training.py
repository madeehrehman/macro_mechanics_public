"""
Run PPO training with log redirection to prevent terminal memory issues.

Usage:
    python run_ppo_training.py
    
This script:
- Redirects all output to a log file
- Shows progress in terminal (optional)
- Handles Ctrl+C gracefully
"""

import sys
import subprocess
from pathlib import Path
from datetime import datetime
import signal

def main():
    """Run training with log redirection."""
    # Create log directory
    log_dir = Path("logs/ppo/training")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # Create log file with timestamp
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"training_{timestamp}.log"
    
    print("=" * 70)
    print("PPO TRAINING WITH LOG REDIRECTION")
    print("=" * 70)
    print(f"\nLog file: {log_file}")
    print("Press Ctrl+C to stop (logs will be preserved)")
    print("=" * 70)
    print()
    
    # Open log file for writing
    with open(log_file, 'w', encoding='utf-8') as log:
        # Write header
        log.write(f"PPO Training Started: {datetime.now()}\n")
        log.write("=" * 70 + "\n\n")
        log.flush()
        
        # Run training script
        try:
            process = subprocess.Popen(
                [sys.executable, "train_sac_agent.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,  # Line buffered
                universal_newlines=True,
            )
            
            # Stream output to both log file and terminal
            for line in process.stdout:
                log.write(line)
                log.flush()
                # Optionally print to terminal (comment out if too verbose)
                # print(line, end='')
            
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
    return 0


if __name__ == "__main__":
    sys.exit(main())

