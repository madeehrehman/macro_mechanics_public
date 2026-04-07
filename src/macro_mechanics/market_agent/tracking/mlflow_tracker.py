"""
MLflow Experiment Tracker for Market Agent

Provides comprehensive experiment tracking including:
- Hyperparameter logging
- Training metrics (rewards, action distributions)
- Model artifacts (checkpoints, final model)
- Learning history and visualizations
- Run comparison and search
"""

import json
import os
import platform
import subprocess
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

try:
    import mlflow
    from mlflow.tracking import MlflowClient
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False
    mlflow = None
    MlflowClient = None


@dataclass
class TrainingRunConfig:
    """Configuration for a training run - logged as hyperparameters."""
    
    # Core training
    total_timesteps: int = 500_000
    learning_rate: float = 5e-5
    buffer_size: int = 1_000_000
    batch_size: int = 256
    gamma: float = 0.99
    exploration_fraction: float = 0.4
    exploration_final_eps: float = 0.05
    learning_starts: int = 100_000
    
    # Early stopping
    patience: int = 5
    early_stopping: bool = True
    min_timesteps: int = 300_000
    
    # Environment
    lookahead_days: int = 5
    transaction_cost_bps: float = 15.0
    reward_scaling: float = 100.0
    
    # Data
    start_year: int = 2001
    val_start_year: int = 2023
    
    # Network architecture
    network_arch: List[int] = field(default_factory=lambda: [2048, 1024, 1024, 512, 512, 256])
    dueling: bool = True
    
    # DQN specific
    train_freq: int = 4
    gradient_steps: int = 2
    target_update_interval: int = 2000
    max_grad_norm: float = 0.5
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MLflow logging."""
        result = asdict(self)
        # Convert list to string for MLflow
        result['network_arch'] = str(result['network_arch'])
        return result


class MLflowExperimentTracker:
    """
    MLflow-based experiment tracker for RL training runs.
    
    Features:
    - Automatic run naming with timestamps
    - Hyperparameter logging
    - Metric tracking (step-by-step and summary)
    - Artifact storage (models, logs, visualizations)
    - System info logging (GPU, Python version, Git commit)
    
    Usage:
        tracker = MLflowExperimentTracker(experiment_name="money_rotation")
        
        with tracker.start_run(config) as run:
            # Training loop
            tracker.log_metrics({"reward": 10.5, "epsilon": 0.3}, step=1000)
            
            # Log model
            tracker.log_model(model, "final_model")
            
            # Log artifacts
            tracker.log_artifact("logs/learning_history.json")
    """
    
    def __init__(
        self,
        experiment_name: str = "money_rotation",
        tracking_uri: Optional[str] = None,
        artifact_location: Optional[str] = None,
    ):
        """
        Initialize MLflow tracker.
        
        Args:
            experiment_name: Name of the MLflow experiment
            tracking_uri: MLflow tracking server URI (default: local ./mlruns)
            artifact_location: Where to store artifacts (default: ./mlruns/artifacts)
        """
        if not MLFLOW_AVAILABLE:
            raise ImportError(
                "MLflow not installed. Install with: pip install mlflow>=2.10.0"
            )
        
        self.experiment_name = experiment_name
        self.tracking_uri = tracking_uri or "file:./mlruns"
        self.artifact_location = artifact_location
        
        # Set tracking URI
        mlflow.set_tracking_uri(self.tracking_uri)
        
        # Create or get experiment
        self.client = MlflowClient()
        experiment = self.client.get_experiment_by_name(experiment_name)
        
        if experiment is None:
            self.experiment_id = self.client.create_experiment(
                experiment_name,
                artifact_location=artifact_location,
            )
        else:
            self.experiment_id = experiment.experiment_id
        
        self.active_run = None
        self.run_id = None
        self.config = None
        
    def start_run(
        self,
        config: TrainingRunConfig,
        run_name: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
    ) -> "MLflowExperimentTracker":
        """
        Start a new MLflow run.
        
        Args:
            config: Training configuration to log
            run_name: Optional custom run name (default: auto-generated)
            tags: Optional additional tags
            
        Returns:
            Self (for context manager usage)
        """
        # Generate run name if not provided
        if run_name is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            run_name = f"run_{timestamp}"
        
        # Prepare tags
        all_tags = self._get_system_tags()
        if tags:
            all_tags.update(tags)
        
        # Start run
        self.active_run = mlflow.start_run(
            experiment_id=self.experiment_id,
            run_name=run_name,
            tags=all_tags,
        )
        self.run_id = self.active_run.info.run_id
        self.config = config
        
        # Log hyperparameters
        mlflow.log_params(config.to_dict())
        
        print(f"\n{'='*70}")
        print(f"   MLflow Run Started: {run_name}")
        print(f"   Run ID: {self.run_id}")
        print(f"   Experiment: {self.experiment_name}")
        print(f"   Tracking URI: {self.tracking_uri}")
        print(f"{'='*70}\n")
        
        return self
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit - end the run."""
        self.end_run(status="FAILED" if exc_type else "FINISHED")
        return False
    
    def end_run(self, status: str = "FINISHED"):
        """
        End the current run.
        
        Args:
            status: Run status (FINISHED, FAILED, KILLED)
        """
        if self.active_run:
            mlflow.end_run(status=status)
            print(f"\n   MLflow Run Ended: {status}")
            print(f"   View at: mlflow ui --backend-store-uri {self.tracking_uri}")
            self.active_run = None
            self.run_id = None
    
    def log_metrics(
        self,
        metrics: Dict[str, float],
        step: Optional[int] = None,
    ):
        """
        Log metrics for the current step.
        
        Args:
            metrics: Dictionary of metric name -> value
            step: Training step (optional)
        """
        if not self.active_run:
            return
        
        for name, value in metrics.items():
            if value is not None and np.isfinite(value):
                mlflow.log_metric(name, float(value), step=step)
    
    def log_action_distribution(
        self,
        action_counts: Dict[int, int],
        action_names: Dict[int, str],
        step: Optional[int] = None,
    ):
        """
        Log action distribution as metrics.
        
        Args:
            action_counts: Action ID -> count
            action_names: Action ID -> name
            step: Training step
        """
        if not self.active_run:
            return
        
        total = sum(action_counts.values())
        if total == 0:
            return
        
        for action_id, count in action_counts.items():
            pct = count / total * 100
            name = action_names.get(action_id, f"action_{action_id}")
            mlflow.log_metric(f"action_pct_{name}", pct, step=step)
        
        # Log entropy
        probs = [c / total for c in action_counts.values() if c > 0]
        entropy = -sum(p * np.log(p + 1e-10) for p in probs)
        max_entropy = np.log(len(action_counts))
        mlflow.log_metric("action_entropy", entropy, step=step)
        mlflow.log_metric("action_entropy_ratio", entropy / max_entropy, step=step)
    
    def log_evaluation_results(
        self,
        mean_reward: float,
        std_reward: float,
        mean_reward_per_step: float,
        action_distribution: Dict[str, int],
        entropy: float,
    ):
        """
        Log final evaluation results.
        
        Args:
            mean_reward: Mean cumulative reward
            std_reward: Std of cumulative reward
            mean_reward_per_step: Mean reward per step
            action_distribution: Action name -> count
            entropy: Action entropy
        """
        if not self.active_run:
            return
        
        mlflow.log_metrics({
            "eval_mean_reward": mean_reward,
            "eval_std_reward": std_reward,
            "eval_mean_reward_per_step": mean_reward_per_step,
            "eval_action_entropy": entropy,
        })
        
        # Log action distribution
        total = sum(action_distribution.values())
        for name, count in action_distribution.items():
            pct = count / total * 100 if total > 0 else 0
            mlflow.log_metric(f"eval_action_{name}", pct)
    
    def log_training_terminated(
        self,
        reason: str,
        final_reward: float,
        final_step: int,
        details: Optional[Dict[str, Any]] = None,
    ):
        """
        Log training termination info.
        
        Args:
            reason: Termination reason (CONVERGED, ACTION_COLLAPSE, etc.)
            final_reward: Final reward achieved
            final_step: Step at termination
            details: Additional termination details
        """
        if not self.active_run:
            return
        
        mlflow.log_metrics({
            "termination_step": final_step,
            "termination_reward": final_reward,
        })
        
        mlflow.set_tag("termination_reason", reason)
        
        if details:
            for key, value in details.items():
                if isinstance(value, (int, float)):
                    mlflow.log_metric(f"termination_{key}", value)
                else:
                    mlflow.set_tag(f"termination_{key}", str(value))
    
    def log_artifact(self, local_path: str, artifact_path: Optional[str] = None):
        """
        Log a file or directory as an artifact.
        
        Args:
            local_path: Path to file or directory
            artifact_path: Destination path in artifact store (optional)
        """
        if not self.active_run:
            return
        
        path = Path(local_path)
        if path.exists():
            if path.is_dir():
                mlflow.log_artifacts(str(path), artifact_path)
            else:
                mlflow.log_artifact(str(path), artifact_path)
    
    def log_model(
        self,
        model,
        artifact_name: str = "model",
        model_type: str = "stable_baselines3",
    ):
        """
        Log a trained model.
        
        For SB3 models, saves to a temp file first since MLflow doesn't
        have native SB3 integration.
        
        Args:
            model: Trained model (SB3 or other)
            artifact_name: Name for the artifact
            model_type: Type of model for loading instructions
        """
        if not self.active_run:
            return
        
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            model_path = Path(tmpdir) / f"{artifact_name}.zip"
            model.save(str(model_path))
            mlflow.log_artifact(str(model_path), artifact_name)
            
            # Log loading instructions
            readme = Path(tmpdir) / "README.md"
            readme.write_text(f"""# Model: {artifact_name}

## Loading

```python
from stable_baselines3 import DQN

model = DQN.load("{artifact_name}.zip")
```

## Training Config

```json
{json.dumps(self.config.to_dict(), indent=2)}
```
""")
            mlflow.log_artifact(str(readme), artifact_name)
    
    def log_learning_history(self, history_path: str):
        """
        Log the learning history JSON file and create visualizations.
        
        Args:
            history_path: Path to learning_history.json
        """
        if not self.active_run:
            return
        
        path = Path(history_path)
        if not path.exists():
            return
        
        # Log the raw file
        mlflow.log_artifact(str(path), "learning_history")
        
        # Parse and log summary metrics
        try:
            with open(path) as f:
                history = json.load(f)
            
            if history:
                # Log final state
                final = history[-1]
                mlflow.log_metric("final_timestep", final.get("timestep", 0))
                mlflow.log_metric("final_switch_rate", final.get("switch_rate", 0))
                
                # Log action evolution
                for action_data in final.get("actions", []):
                    name = action_data.get("action", "unknown")
                    freq = action_data.get("freq", 0)
                    mlflow.log_metric(f"final_action_{name}", freq)
                    
        except Exception as e:
            print(f"   Warning: Could not parse learning history: {e}")
    
    def log_data_info(
        self,
        train_size: int,
        val_size: int,
        feature_count: int,
        train_date_range: str,
        val_date_range: str,
    ):
        """
        Log dataset information.
        
        Args:
            train_size: Number of training samples
            val_size: Number of validation samples
            feature_count: Number of features
            train_date_range: Training date range string
            val_date_range: Validation date range string
        """
        if not self.active_run:
            return
        
        mlflow.log_params({
            "data_train_size": train_size,
            "data_val_size": val_size,
            "data_feature_count": feature_count,
        })
        
        mlflow.set_tags({
            "data_train_range": train_date_range,
            "data_val_range": val_date_range,
        })
    
    def _get_system_tags(self) -> Dict[str, str]:
        """Get system information as tags."""
        tags = {
            "platform": platform.system(),
            "python_version": platform.python_version(),
            "hostname": platform.node(),
        }
        
        # GPU info
        try:
            import torch
            if torch.cuda.is_available():
                tags["gpu"] = torch.cuda.get_device_name(0)
                tags["cuda_version"] = torch.version.cuda or "N/A"
            else:
                tags["gpu"] = "CPU"
        except ImportError:
            tags["gpu"] = "Unknown"
        
        # Git commit
        try:
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                tags["git_commit"] = result.stdout.strip()[:8]
        except Exception:
            pass
        
        return tags
    
    @classmethod
    def list_runs(
        cls,
        experiment_name: str = "money_rotation",
        tracking_uri: str = "file:./mlruns",
        max_results: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        List recent runs for an experiment.
        
        Args:
            experiment_name: Name of experiment
            tracking_uri: MLflow tracking URI
            max_results: Maximum runs to return
            
        Returns:
            List of run info dictionaries
        """
        if not MLFLOW_AVAILABLE:
            return []
        
        mlflow.set_tracking_uri(tracking_uri)
        client = MlflowClient()
        
        experiment = client.get_experiment_by_name(experiment_name)
        if not experiment:
            return []
        
        runs = client.search_runs(
            experiment_ids=[experiment.experiment_id],
            order_by=["start_time DESC"],
            max_results=max_results,
        )
        
        results = []
        for run in runs:
            info = {
                "run_id": run.info.run_id,
                "run_name": run.info.run_name,
                "status": run.info.status,
                "start_time": datetime.fromtimestamp(run.info.start_time / 1000),
                "end_time": datetime.fromtimestamp(run.info.end_time / 1000) if run.info.end_time else None,
                "params": dict(run.data.params),
                "metrics": dict(run.data.metrics),
                "tags": dict(run.data.tags),
            }
            results.append(info)
        
        return results
    
    @classmethod
    def compare_runs(
        cls,
        run_ids: List[str],
        experiment_name: str = "money_rotation",
        tracking_uri: str = "file:./mlruns",
    ) -> Dict[str, Any]:
        """
        Compare multiple runs side-by-side.
        
        Args:
            run_ids: List of run IDs to compare
            experiment_name: Experiment name
            tracking_uri: MLflow tracking URI
            
        Returns:
            Comparison dictionary with params and metrics
        """
        if not MLFLOW_AVAILABLE:
            return {}
        
        mlflow.set_tracking_uri(tracking_uri)
        client = MlflowClient()
        
        comparison = {
            "params": {},
            "metrics": {},
        }
        
        for run_id in run_ids:
            try:
                run = client.get_run(run_id)
                run_name = run.info.run_name or run_id[:8]
                
                for param, value in run.data.params.items():
                    if param not in comparison["params"]:
                        comparison["params"][param] = {}
                    comparison["params"][param][run_name] = value
                
                for metric, value in run.data.metrics.items():
                    if metric not in comparison["metrics"]:
                        comparison["metrics"][metric] = {}
                    comparison["metrics"][metric][run_name] = value
                    
            except Exception as e:
                print(f"Warning: Could not load run {run_id}: {e}")
        
        return comparison

