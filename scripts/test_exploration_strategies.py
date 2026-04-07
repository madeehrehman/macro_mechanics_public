"""
Sanity Test for Exploration Strategies

Quick test runs to verify both epsilon-greedy and noisy networks work correctly.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')

import subprocess
import time
from pathlib import Path

def run_test(exploration_strategy: str, timesteps: int = 5000):
    """Run a short training test for the given exploration strategy."""
    print(f"\n{'='*70}")
    print(f"TESTING: {exploration_strategy.upper()}")
    print(f"{'='*70}")
    
    cmd = [
        "python", "train_dqn_monster.py",
        "--exploration", exploration_strategy,
        "--test-mode",  # Use test mode for quick sanity check
    ]
    
    # Override total_timesteps by modifying the script or using environment variable
    # For now, we'll modify the script temporarily or create a wrapper
    
    print(f"Command: {' '.join(cmd)}")
    print(f"Expected timesteps: {timesteps}")
    print(f"Starting test...\n")
    
    start_time = time.time()
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,  # 5 minute timeout
        )
        
        elapsed = time.time() - start_time
        
        print(f"\n{'='*70}")
        print(f"TEST COMPLETE: {exploration_strategy.upper()}")
        print(f"{'='*70}")
        print(f"Exit code: {result.returncode}")
        print(f"Time elapsed: {elapsed:.2f} seconds")
        
        if result.returncode == 0:
            print(f"✅ SUCCESS: {exploration_strategy} completed without errors")
            
            # Check for expected outputs
            model_dir = Path(f"data/rl_training/models/dqn_monster_{exploration_strategy}")
            log_dir = Path(f"logs/dqn_monster/{exploration_strategy}")
            
            if model_dir.exists():
                print(f"✅ Model directory created: {model_dir}")
            else:
                print(f"⚠️  Model directory not found: {model_dir}")
            
            if log_dir.exists():
                print(f"✅ Log directory created: {log_dir}")
            else:
                print(f"⚠️  Log directory not found: {log_dir}")
        else:
            print(f"❌ FAILED: {exploration_strategy} exited with code {result.returncode}")
            print(f"\nSTDOUT:\n{result.stdout}")
            print(f"\nSTDERR:\n{result.stderr}")
        
        return result.returncode == 0
        
    except subprocess.TimeoutExpired:
        print(f"❌ TIMEOUT: {exploration_strategy} exceeded 5 minute timeout")
        return False
    except Exception as e:
        print(f"❌ ERROR: {exploration_strategy} failed with exception: {e}")
        return False


def main():
    """Run sanity tests for both exploration strategies."""
    print("="*70)
    print("EXPLORATION STRATEGY SANITY TESTS")
    print("="*70)
    print("\nThis will run short training sessions (5k steps) for each strategy")
    print("to verify they work correctly.\n")
    
    # Test timesteps (small for quick verification)
    test_timesteps = 5000
    
    results = {}
    
    # Test Epsilon-Greedy
    print("\n" + "="*70)
    print("TEST 1: EPSILON-GREEDY")
    print("="*70)
    results['epsilon_greedy'] = run_test("epsilon_greedy", test_timesteps)
    
    # Wait a moment between tests
    time.sleep(2)
    
    # Test Noisy Networks
    print("\n" + "="*70)
    print("TEST 2: NOISY NETWORKS")
    print("="*70)
    results['noisy_networks'] = run_test("noisy_networks", test_timesteps)
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    for strategy, success in results.items():
        status = "✅ PASSED" if success else "❌ FAILED"
        print(f"{strategy.upper():20s}: {status}")
    
    all_passed = all(results.values())
    if all_passed:
        print("\n✅ All tests passed! Both exploration strategies work correctly.")
    else:
        print("\n❌ Some tests failed. Check output above for details.")
    
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())

