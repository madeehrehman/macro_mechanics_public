"""
Run Balanced PPO Training with Log Redirection

This fixes the "pansy" problem by balancing rewards.
"""

import sys
import subprocess
from pathlib import Path
from datetime import datetime

def main():
    """Run training with log redirection."""
    log_dir = Path("logs/ppo_balanced/training")
    log_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"training_{timestamp}.log"
    
    print("=" * 70)
    print("BALANCED PPO TRAINING (LESS DEFENSIVE)")
    print("=" * 70)
    print(f"\nLog file: {log_file}")
    print("Press Ctrl+C to stop (logs will be preserved)")
    print("\nFixes:")
    print("  - Optimistic regime bonuses (EASING, RISK_ON, GOLDILOCKS: +3.0)")
    print("  - TIGHTENING penalty when over-used (>50%: -2.0)")
    print("  - More exploration (ent_coef: 0.08)")
    print("  - Balanced reward structure")
    print("=" * 70)
    print()
    
    with open(log_file, 'w', encoding='utf-8') as log:
        log.write(f"Balanced PPO Training Started: {datetime.now()}\n")
        log.write("=" * 70 + "\n")
        log.write("FIXES:\n")
        log.write("  1. Optimistic regime bonuses (EASING, RISK_ON, GOLDILOCKS: +3.0)\n")
        log.write("  2. TIGHTENING penalty when over-used (>50%: -2.0)\n")
        log.write("  3. More exploration (ent_coef: 0.08)\n")
        log.write("  4. Balanced reward structure\n")
        log.write("=" * 70 + "\n\n")
        log.flush()
        
        try:
            process = subprocess.Popen(
                [sys.executable, "train_ppo_balanced.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
            )
            
            for line in process.stdout:
                log.write(line)
                log.flush()
                if any(keyword in line.lower() for keyword in [
                    'training', 'evaluating', 'saving', 'complete', 
                    'reward', 'regime', 'error', 'warning', 'success'
                ]):
                    print(line, end='')
            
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
    print(f"\nTo monitor progress:")
    print(f"  Get-Content {log_file} -Tail 50 -Wait")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())

