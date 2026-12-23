"""Phase 10 — feedback loop: corrections -> golden set -> retrain.

The user corrects a categorization; the correction is stored (private), promoted into
the human-verified golden set, and folded into the classical-ML categorizer's training
data. Retraining then shows measured before/after accuracy — a closed learning loop.
"""
