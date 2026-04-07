"""
Decision Transformer for Market Regime Classification

A transformer-based offline RL agent that learns regime classification
from historical sequences of market states, actions, and rewards.

Architecture:
- GPT-style causal transformer
- Input: (return-to-go, state, action) triples
- Output: Next action prediction

Key Innovation:
- Conditions on desired return (accuracy) at inference
- Can learn from offline historical data
- Captures long-range dependencies in market regimes

References:
- "Decision Transformer" (Chen et al., 2021)
- "Offline RL as Sequence Modeling" (Janner et al., 2021)
"""

import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
from loguru import logger

# Device configuration
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


@dataclass
class DTConfig:
    """Decision Transformer configuration."""
    # Model
    state_dim: int = 16
    action_dim: int = 8
    hidden_dim: int = 128
    n_layers: int = 4
    n_heads: int = 4
    max_length: int = 20  # Context window
    dropout: float = 0.1
    
    # Training
    batch_size: int = 64
    learning_rate: float = 1e-4
    weight_decay: float = 1e-4
    n_epochs: int = 100
    warmup_steps: int = 1000
    use_class_weights: bool = True  # Apply inverse frequency class weighting
    use_focal_loss: bool = True  # Use focal loss for rare classes
    focal_alpha: Optional[torch.Tensor] = None  # Class weights for focal loss
    focal_gamma: float = 2.0  # Focusing parameter (higher = more focus on hard examples)
    
    # Inference
    target_return: float = 0.8  # Desired accuracy


class CausalSelfAttention(nn.Module):
    """Causal self-attention for sequence modeling."""
    
    def __init__(self, config: DTConfig):
        super().__init__()
        
        assert config.hidden_dim % config.n_heads == 0
        
        self.n_heads = config.n_heads
        self.head_dim = config.hidden_dim // config.n_heads
        
        self.key = nn.Linear(config.hidden_dim, config.hidden_dim)
        self.query = nn.Linear(config.hidden_dim, config.hidden_dim)
        self.value = nn.Linear(config.hidden_dim, config.hidden_dim)
        
        self.proj = nn.Linear(config.hidden_dim, config.hidden_dim)
        self.dropout = nn.Dropout(config.dropout)
        
        # Causal mask
        self.register_buffer(
            "mask",
            torch.tril(torch.ones(config.max_length * 3, config.max_length * 3))
            .view(1, 1, config.max_length * 3, config.max_length * 3)
        )
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, C = x.size()
        
        # Compute Q, K, V
        k = self.key(x).view(B, T, self.n_heads, self.head_dim).transpose(1, 2)
        q = self.query(x).view(B, T, self.n_heads, self.head_dim).transpose(1, 2)
        v = self.value(x).view(B, T, self.n_heads, self.head_dim).transpose(1, 2)
        
        # Attention
        att = (q @ k.transpose(-2, -1)) * (1.0 / math.sqrt(self.head_dim))
        att = att.masked_fill(self.mask[:, :, :T, :T] == 0, float('-inf'))
        att = F.softmax(att, dim=-1)
        att = self.dropout(att)
        
        y = att @ v
        y = y.transpose(1, 2).contiguous().view(B, T, C)
        
        return self.proj(y)


class TransformerBlock(nn.Module):
    """Transformer block with causal attention."""
    
    def __init__(self, config: DTConfig):
        super().__init__()
        
        self.ln1 = nn.LayerNorm(config.hidden_dim)
        self.attn = CausalSelfAttention(config)
        self.ln2 = nn.LayerNorm(config.hidden_dim)
        self.mlp = nn.Sequential(
            nn.Linear(config.hidden_dim, 4 * config.hidden_dim),
            nn.GELU(),
            nn.Linear(4 * config.hidden_dim, config.hidden_dim),
            nn.Dropout(config.dropout),
        )
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = x + self.attn(self.ln1(x))
        x = x + self.mlp(self.ln2(x))
        return x


class DecisionTransformer(nn.Module):
    """
    Decision Transformer for regime classification.
    
    Input sequence: [R_0, s_0, a_0, R_1, s_1, a_1, ...]
    where R = return-to-go, s = state, a = action
    """
    
    def __init__(self, config: DTConfig):
        super().__init__()
        
        self.config = config
        self.hidden_dim = config.hidden_dim
        
        # Embeddings
        self.embed_return = nn.Linear(1, config.hidden_dim)
        self.embed_state = nn.Linear(config.state_dim, config.hidden_dim)
        self.embed_action = nn.Embedding(config.action_dim, config.hidden_dim)
        
        # Positional encoding
        self.embed_timestep = nn.Embedding(config.max_length, config.hidden_dim)
        
        self.embed_ln = nn.LayerNorm(config.hidden_dim)
        self.drop = nn.Dropout(config.dropout)
        
        # Transformer blocks
        self.blocks = nn.ModuleList([
            TransformerBlock(config) for _ in range(config.n_layers)
        ])
        
        # Output head (predict action)
        self.ln_f = nn.LayerNorm(config.hidden_dim)
        self.head = nn.Linear(config.hidden_dim, config.action_dim)
        
        # Initialize weights
        self.apply(self._init_weights)
        
        logger.info(f"Decision Transformer: {sum(p.numel() for p in self.parameters()):,} parameters")
    
    def _init_weights(self, module):
        if isinstance(module, (nn.Linear, nn.Embedding)):
            module.weight.data.normal_(mean=0.0, std=0.02)
            if isinstance(module, nn.Linear) and module.bias is not None:
                module.bias.data.zero_()
        elif isinstance(module, nn.LayerNorm):
            module.bias.data.zero_()
            module.weight.data.fill_(1.0)
    
    def forward(
        self,
        states: torch.Tensor,
        actions: torch.Tensor,
        returns_to_go: torch.Tensor,
        timesteps: torch.Tensor,
    ) -> torch.Tensor:
        """
        Forward pass.
        
        Args:
            states: (B, T, state_dim)
            actions: (B, T)
            returns_to_go: (B, T, 1)
            timesteps: (B, T)
            
        Returns:
            action_logits: (B, T, action_dim)
        """
        B, T, _ = states.shape
        
        # Embeddings
        state_emb = self.embed_state(states)
        action_emb = self.embed_action(actions)
        return_emb = self.embed_return(returns_to_go)
        time_emb = self.embed_timestep(timesteps)
        
        # Add positional encoding
        state_emb = state_emb + time_emb
        action_emb = action_emb + time_emb
        return_emb = return_emb + time_emb
        
        # Interleave: [R_0, s_0, a_0, R_1, s_1, a_1, ...]
        stacked = torch.stack([return_emb, state_emb, action_emb], dim=2)
        stacked = stacked.reshape(B, 3 * T, self.hidden_dim)
        
        # Transformer
        x = self.drop(self.embed_ln(stacked))
        for block in self.blocks:
            x = block(x)
        x = self.ln_f(x)
        
        # Get state position outputs (predict action from state)
        x = x[:, 1::3, :]  # Get positions after states
        
        return self.head(x)
    
    def get_action(
        self,
        states: torch.Tensor,
        actions: torch.Tensor,
        returns_to_go: torch.Tensor,
        timesteps: torch.Tensor,
    ) -> int:
        """Get action for current state."""
        logits = self.forward(states, actions, returns_to_go, timesteps)
        return logits[:, -1, :].argmax(dim=-1).item()


class RegimeTrajectoryDataset(Dataset):
    """Dataset of regime classification trajectories."""
    
    def __init__(
        self,
        states: np.ndarray,
        actions: np.ndarray,
        rewards: np.ndarray,
        max_length: int = 20,
    ):
        """
        Args:
            states: (N, state_dim) array of states
            actions: (N,) array of actions
            rewards: (N,) array of rewards
            max_length: Context window size
        """
        self.states = states
        self.actions = actions
        self.rewards = rewards
        self.max_length = max_length
        
        # Compute returns-to-go
        self.returns_to_go = self._compute_rtg(rewards)
    
    def _compute_rtg(self, rewards: np.ndarray) -> np.ndarray:
        """Compute return-to-go for each timestep."""
        rtg = np.zeros_like(rewards)
        rtg[-1] = rewards[-1]
        for i in range(len(rewards) - 2, -1, -1):
            rtg[i] = rewards[i] + 0.99 * rtg[i + 1]  # Discounted
        return rtg
    
    def __len__(self) -> int:
        return max(0, len(self.states) - self.max_length)
    
    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        # Get sequence
        states = self.states[idx:idx + self.max_length]
        actions = self.actions[idx:idx + self.max_length]
        rtg = self.returns_to_go[idx:idx + self.max_length]
        timesteps = np.arange(self.max_length)
        
        return {
            "states": torch.FloatTensor(states),
            "actions": torch.LongTensor(actions),
            "returns_to_go": torch.FloatTensor(rtg).unsqueeze(-1),
            "timesteps": torch.LongTensor(timesteps),
        }


class DecisionTransformerTrainer:
    """Trainer for Decision Transformer."""
    
    def __init__(
        self,
        model: DecisionTransformer,
        config: DTConfig,
        class_weights: Optional[torch.Tensor] = None,
    ):
        self.model = model.to(DEVICE)
        self.config = config
        
        # Class weights for handling imbalanced data
        if class_weights is not None:
            self.class_weights = class_weights.to(DEVICE)
            logger.info(f"Using class weights: {class_weights.cpu().numpy()}")
        else:
            self.class_weights = None
        
        self.optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=config.learning_rate,
            weight_decay=config.weight_decay,
        )
        
        self.scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            self.optimizer, T_max=config.n_epochs
        )
    
    def evaluate(
        self,
        dataloader: DataLoader,
        return_confusion_matrix: bool = False,
    ) -> Dict[str, Any]:
        """
        Evaluate model on validation/test set.
        
        Returns:
            Dictionary with metrics: loss, accuracy, f1_macro, per_class_metrics, confusion_matrix
        """
        self.model.eval()
        
        total_loss = 0
        all_preds = []
        all_targets = []
        
        with torch.no_grad():
            for batch in dataloader:
                states = batch["states"].to(DEVICE)
                actions = batch["actions"].to(DEVICE)
                rtg = batch["returns_to_go"].to(DEVICE)
                timesteps = batch["timesteps"].to(DEVICE)
                
                # Forward
                logits = self.model(states, actions, rtg, timesteps)
                
                # Loss (same as training)
                logits_flat = logits[:, :-1, :].reshape(-1, self.config.action_dim)
                targets_flat = actions[:, 1:].reshape(-1)
                
                if self.config.use_focal_loss and self.class_weights is not None:
                    ce_loss = F.cross_entropy(
                        logits_flat,
                        targets_flat,
                        weight=self.class_weights,
                        reduction='none',
                    )
                    p = torch.exp(-ce_loss)
                    focal_weight = (1 - p) ** self.config.focal_gamma
                    if self.config.focal_alpha is not None:
                        alpha_t = self.config.focal_alpha[targets_flat]
                        focal_weight = alpha_t * focal_weight
                    loss = (focal_weight * ce_loss).mean()
                else:
                    loss = F.cross_entropy(
                        logits_flat,
                        targets_flat,
                        weight=self.class_weights,
                    )
                total_loss += loss.item()
                
                # Predictions
                preds = logits[:, :-1, :].argmax(dim=-1)
                targets = actions[:, 1:]
                
                all_preds.append(preds.cpu().numpy().flatten())
                all_targets.append(targets.cpu().numpy().flatten())
        
        # Concatenate all predictions
        all_preds = np.concatenate(all_preds)
        all_targets = np.concatenate(all_targets)
        
        # Calculate metrics
        accuracy = (all_preds == all_targets).mean()
        avg_loss = total_loss / len(dataloader)
        
        # Per-class metrics
        from sklearn.metrics import precision_recall_fscore_support, confusion_matrix
        
        precision, recall, f1, support = precision_recall_fscore_support(
            all_targets,
            all_preds,
            labels=list(range(self.config.action_dim)),
            zero_division=0,
        )
        
        # Macro-averaged F1 (important for imbalanced data)
        f1_macro = f1.mean()
        
        # Per-class metrics
        per_class_metrics = {}
        for i in range(self.config.action_dim):
            per_class_metrics[i] = {
                "precision": float(precision[i]),
                "recall": float(recall[i]),
                "f1": float(f1[i]),
                "support": int(support[i]),
            }
        
        results = {
            "loss": avg_loss,
            "accuracy": accuracy,
            "f1_macro": f1_macro,
            "per_class_metrics": per_class_metrics,
        }
        
        if return_confusion_matrix:
            cm = confusion_matrix(
                all_targets,
                all_preds,
                labels=list(range(self.config.action_dim)),
            )
            results["confusion_matrix"] = cm.tolist()
        
        return results
    
    def train(
        self,
        train_dataset: RegimeTrajectoryDataset,
        val_dataset: Optional[RegimeTrajectoryDataset] = None,
    ) -> Dict[str, List[float]]:
        """
        Train the model with optional validation.
        
        Args:
            train_dataset: Training dataset
            val_dataset: Optional validation dataset
            
        Returns:
            History dictionary with training and validation metrics
        """
        train_loader = DataLoader(
            train_dataset,
            batch_size=self.config.batch_size,
            shuffle=True,
            num_workers=0,
        )
        
        val_loader = None
        if val_dataset is not None:
            val_loader = DataLoader(
                val_dataset,
                batch_size=self.config.batch_size,
                shuffle=False,
                num_workers=0,
            )
        
        history = {
            "train_loss": [],
            "train_accuracy": [],
            "val_loss": [],
            "val_accuracy": [],
            "val_f1_macro": [],
        }
        
        best_val_f1 = -1.0
        best_epoch = 0
        
        for epoch in range(self.config.n_epochs):
            # Training
            self.model.train()
            epoch_loss = 0
            epoch_correct = 0
            epoch_total = 0
            
            for batch in train_loader:
                states = batch["states"].to(DEVICE)
                actions = batch["actions"].to(DEVICE)
                rtg = batch["returns_to_go"].to(DEVICE)
                timesteps = batch["timesteps"].to(DEVICE)
                
                # Forward
                logits = self.model(states, actions, rtg, timesteps)
                
                # Loss (cross-entropy or focal loss)
                logits_flat = logits[:, :-1, :].reshape(-1, self.config.action_dim)
                targets_flat = actions[:, 1:].reshape(-1)
                
                if self.config.use_focal_loss and self.class_weights is not None:
                    # Focal Loss: FL = -α(1-p)^γ * log(p)
                    # Focuses on hard examples (misclassified)
                    ce_loss = F.cross_entropy(
                        logits_flat,
                        targets_flat,
                        weight=self.class_weights,
                        reduction='none',
                    )
                    
                    # Get probabilities
                    p = torch.exp(-ce_loss)  # p = exp(-CE) for correct class
                    
                    # Focal term: (1-p)^γ
                    focal_weight = (1 - p) ** self.config.focal_gamma
                    
                    # Apply alpha (class weights) and focal weight
                    if self.config.focal_alpha is not None:
                        alpha_t = self.config.focal_alpha[targets_flat]
                        focal_weight = alpha_t * focal_weight
                    
                    loss = (focal_weight * ce_loss).mean()
                else:
                    # Standard weighted cross-entropy
                    loss = F.cross_entropy(
                        logits_flat,
                        targets_flat,
                        weight=self.class_weights,
                    )
                
                # Backward
                self.optimizer.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                self.optimizer.step()
                
                # Metrics
                epoch_loss += loss.item()
                preds = logits[:, :-1, :].argmax(dim=-1)
                epoch_correct += (preds == actions[:, 1:]).sum().item()
                epoch_total += actions[:, 1:].numel()
            
            self.scheduler.step()
            
            train_loss = epoch_loss / len(train_loader)
            train_accuracy = epoch_correct / epoch_total
            
            history["train_loss"].append(train_loss)
            history["train_accuracy"].append(train_accuracy)
            
            # Validation
            if val_loader is not None:
                val_metrics = self.evaluate(val_loader)
                history["val_loss"].append(val_metrics["loss"])
                history["val_accuracy"].append(val_metrics["accuracy"])
                history["val_f1_macro"].append(val_metrics["f1_macro"])
                
                # Track best model
                if val_metrics["f1_macro"] > best_val_f1:
                    best_val_f1 = val_metrics["f1_macro"]
                    best_epoch = epoch + 1
                
                if (epoch + 1) % 10 == 0:
                    logger.info(
                        f"Epoch {epoch+1}/{self.config.n_epochs}: "
                        f"train_loss={train_loss:.4f}, train_acc={train_accuracy:.2%}, "
                        f"val_loss={val_metrics['loss']:.4f}, val_acc={val_metrics['accuracy']:.2%}, "
                        f"val_f1_macro={val_metrics['f1_macro']:.4f}"
                    )
            else:
                if (epoch + 1) % 10 == 0:
                    logger.info(
                        f"Epoch {epoch+1}/{self.config.n_epochs}: "
                        f"loss={train_loss:.4f}, accuracy={train_accuracy:.2%}"
                    )
        
        if val_loader is not None:
            logger.info(f"Best validation F1-macro: {best_val_f1:.4f} at epoch {best_epoch}")
            history["best_val_f1"] = best_val_f1
            history["best_epoch"] = best_epoch
        
        return history
    
    def save(self, path: str):
        """Save model checkpoint."""
        # Save config as dict to avoid pickle issues with __main__
        config_dict = {
            "state_dim": self.config.state_dim,
            "action_dim": self.config.action_dim,
            "hidden_dim": self.config.hidden_dim,
            "n_layers": self.config.n_layers,
            "n_heads": self.config.n_heads,
            "max_length": self.config.max_length,
            "dropout": self.config.dropout,
        }
        torch.save({
            "model_state_dict": self.model.state_dict(),
            "config_dict": config_dict,
        }, path)
        logger.info(f"Saved model to {path}")
    
    def load(self, path: str):
        """Load model checkpoint."""
        checkpoint = torch.load(path, map_location=DEVICE, weights_only=False)
        self.model.load_state_dict(checkpoint["model_state_dict"])
        logger.info(f"Loaded model from {path}")


class MacroRLAgent:
    """
    Macro RL Agent for regime classification.
    
    Combines Decision Transformer with Fed sentiment analysis
    for state-of-the-art regime prediction.
    """
    
    def __init__(
        self,
        model_path: Optional[str] = None,
        config: Optional[DTConfig] = None,
    ):
        self.config = config or DTConfig()
        self.model = DecisionTransformer(self.config)
        
        if model_path and Path(model_path).exists():
            checkpoint = torch.load(model_path, map_location=DEVICE, weights_only=False)
            # Reconstruct config from dict if saved that way
            if "config_dict" in checkpoint:
                cfg = checkpoint["config_dict"]
                self.config = DTConfig(
                    state_dim=cfg.get("state_dim", 16),
                    action_dim=cfg.get("action_dim", 8),
                    hidden_dim=cfg.get("hidden_dim", 128),
                    n_layers=cfg.get("n_layers", 4),
                    n_heads=cfg.get("n_heads", 4),
                    max_length=cfg.get("max_length", 20),
                    dropout=cfg.get("dropout", 0.1),
                )
                self.model = DecisionTransformer(self.config)
            self.model.load_state_dict(checkpoint["model_state_dict"])
            self.model.eval()
            logger.info(f"Loaded agent from {model_path}")
        
        # Context buffers
        self.state_buffer = []
        self.action_buffer = []
        self.rtg_buffer = []
    
    def reset(self, target_return: float = 0.8):
        """Reset agent for new episode."""
        self.state_buffer = []
        self.action_buffer = [0]  # Initial dummy action
        self.rtg_buffer = [target_return]
    
    def predict_regime(
        self,
        state: np.ndarray,
        target_return: float = 0.8,
    ) -> Tuple[int, np.ndarray]:
        """
        Predict market regime from current state.
        
        Args:
            state: Current market state (state_dim,)
            target_return: Desired accuracy (conditions the model)
            
        Returns:
            action: Predicted regime (0-7)
            probs: Probability distribution over regimes
        """
        self.model.eval()
        
        # Add to buffer
        self.state_buffer.append(state)
        
        # Prepare inputs
        max_len = self.config.max_length
        
        # Pad or truncate
        states = self.state_buffer[-max_len:]
        actions = self.action_buffer[-max_len:]
        
        # Pad if needed
        pad_len = max_len - len(states)
        if pad_len > 0:
            states = [np.zeros(self.config.state_dim)] * pad_len + states
            actions = [0] * pad_len + actions
        
        rtg = [target_return] * max_len
        timesteps = list(range(max_len))
        
        # Convert to tensors
        states_t = torch.FloatTensor(np.array(states)).unsqueeze(0).to(DEVICE)
        actions_t = torch.LongTensor(actions).unsqueeze(0).to(DEVICE)
        rtg_t = torch.FloatTensor(rtg).unsqueeze(0).unsqueeze(-1).to(DEVICE)
        timesteps_t = torch.LongTensor(timesteps).unsqueeze(0).to(DEVICE)
        
        # Forward
        with torch.no_grad():
            logits = self.model(states_t, actions_t, rtg_t, timesteps_t)
            probs = F.softmax(logits[:, -1, :], dim=-1).cpu().numpy()[0]
            action = probs.argmax()
        
        # Update buffers
        self.action_buffer.append(action)
        
        return action, probs
    
    @property
    def regime_names(self) -> List[str]:
        """Get regime names."""
        from .regime_env import RegimeAction
        return [r.name for r in RegimeAction]


# =============================================================================
# Demo & Training Script
# =============================================================================

def calculate_class_weights(labels: np.ndarray, num_classes: int) -> torch.Tensor:
    """
    Calculate inverse frequency class weights for imbalanced data.
    
    Args:
        labels: Array of class labels (0 to num_classes-1)
        num_classes: Total number of classes
        
    Returns:
        Tensor of class weights (num_classes,)
    """
    from collections import Counter
    
    # Count samples per class
    class_counts = Counter(labels)
    total_samples = len(labels)
    
    # Calculate inverse frequency weights
    weights = np.ones(num_classes, dtype=np.float32)
    for class_idx in range(num_classes):
        count = class_counts.get(class_idx, 1)  # Avoid division by zero
        # Inverse frequency: total_samples / (num_classes * count)
        weights[class_idx] = total_samples / (num_classes * count)
    
    # Normalize so max weight is reasonable (optional - helps with stability)
    # Keep weights as-is for maximum effect on rare classes
    
    logger.info(f"Class distribution: {dict(class_counts)}")
    logger.info(f"Class weights: {dict(zip(range(num_classes), weights))}")
    
    return torch.FloatTensor(weights)


def train_from_ground_truth():
    """Train Decision Transformer from ground truth data."""
    import sys
    import pandas as pd
    sys.stdout.reconfigure(encoding='utf-8')
    
    from .regime_features import RegimeFeaturePipeline
    from .ground_truth_regimes import get_regime_for_date, MarketRegime
    from macro_mechanics.config import Config
    from datetime import date
    
    print("=" * 60)
    print("DECISION TRANSFORMER TRAINING")
    print("=" * 60)
    
    # Load feature matrix
    print("\n1. Building feature matrix...")
    config = Config()
    pipeline = RegimeFeaturePipeline(config.database)
    df = pipeline.build_feature_matrix(
        start_date=date(2016, 1, 1),
        end_date=date(2024, 12, 31),
        include_labels=True,
    )
    
    if df is None or len(df) == 0:
        print("ERROR: No data available")
        return
    
    print(f"   Loaded {len(df)} samples")
    
    # Prepare arrays - use features from the pipeline
    feature_cols = [
        'move_percentile', 'vix_percentile', 'move_vix_ratio',
        'fed_funds', 'curve_10y2y', 'real_rate',
        'cpi_yoy', 'cpi_momentum', 'spy_tlt_corr',
        'vix_acceleration', 'curve_slope_change', 'hy_spread_change',
    ]
    
    # Fill missing features with defaults
    for col in feature_cols:
        if col not in df.columns:
            df[col] = 0.0
    
    states = df[feature_cols].fillna(0).values
    
    # Get ground truth labels from the 'regime' column
    # The regime column contains string labels like 'CRISIS', 'EASING', etc.
    regime_to_idx = {r.name: i for i, r in enumerate(MarketRegime)}
    
    labels = []
    for _, row in df.iterrows():
        regime_str = row.get('regime')
        if pd.notna(regime_str) and regime_str in regime_to_idx:
            labels.append(regime_to_idx[regime_str])
        else:
            labels.append(-1)  # Unknown
    
    labels = np.array(labels)
    
    # Filter to labeled data
    mask = labels >= 0
    states = states[mask]
    labels = labels[mask]
    
    print(f"   Labeled samples: {len(labels)}")
    
    # Calculate class weights (inverse frequency)
    num_classes = len(MarketRegime)
    class_weights = calculate_class_weights(labels, num_classes)
    
    # Print class distribution
    from collections import Counter
    class_counts = Counter(labels)
    print("\n   Class Distribution:")
    for regime in MarketRegime:
        idx = regime_to_idx[regime.name]
        count = class_counts.get(idx, 0)
        weight = class_weights[idx].item()
        print(f"     {regime.name:20s}: {count:4d} samples, weight={weight:.2f}")
    
    # Create rewards (1 for correct, 0 for unknown)
    rewards = np.ones(len(labels)) * 0.5  # Neutral reward initially
    
    # Create dataset
    print("\n2. Creating trajectory dataset...")
    dt_config = DTConfig(
        state_dim=len(feature_cols),
        action_dim=num_classes,
        hidden_dim=128,
        n_layers=4,
        n_heads=4,
        max_length=20,
        n_epochs=50,
        batch_size=32,
        use_class_weights=True,
    )
    
    dataset = RegimeTrajectoryDataset(
        states=states,
        actions=labels,
        rewards=rewards,
        max_length=dt_config.max_length,
    )
    
    print(f"   Dataset size: {len(dataset)} sequences")
    
    # Create model and trainer with class weights
    print("\n3. Training Decision Transformer...")
    model = DecisionTransformer(dt_config)
    trainer = DecisionTransformerTrainer(
        model, 
        dt_config,
        class_weights=class_weights if dt_config.use_class_weights else None,
    )
    
    history = trainer.train(dataset)
    
    # Save model
    model_path = Path(__file__).parent / "models" / "decision_transformer.pt"
    model_path.parent.mkdir(exist_ok=True)
    trainer.save(str(model_path))
    
    # Report results
    print("\n" + "=" * 60)
    print("TRAINING COMPLETE")
    print("=" * 60)
    print(f"Final loss: {history['loss'][-1]:.4f}")
    print(f"Final accuracy: {history['accuracy'][-1]:.2%}")
    print(f"Model saved to: {model_path}")


if __name__ == "__main__":
    train_from_ground_truth()

