"""
Clean logs and models directories for fresh training.
"""

import shutil
from pathlib import Path

print("=" * 70)
print("CLEANING TRAINING DATA")
print("=" * 70)

logs_dir = Path("logs/ppo_crisis_aware")
models_dir = Path("data/rl_training/models/ppo_crisis_aware")

# Remove logs
if logs_dir.exists():
    shutil.rmtree(logs_dir)
    print(f"  [REMOVED] Logs directory: {logs_dir}")
else:
    print(f"  [SKIP] Logs directory not found: {logs_dir}")

# Remove models
if models_dir.exists():
    shutil.rmtree(models_dir)
    print(f"  [REMOVED] Models directory: {models_dir}")
else:
    print(f"  [SKIP] Models directory not found: {models_dir}")

print("\n" + "=" * 70)
print("READY FOR FRESH TRAINING")
print("=" * 70)
print("\nAll previous training data has been removed.")
print("You can now run: python train_ppo_crisis_aware.py")

