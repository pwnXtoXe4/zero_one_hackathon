"""moonshot — shared evaluation toolkit for the prediction-moonshot experiments.

All experiments (E1..E7, see RESEARCH_INPUTS.md) MUST evaluate through this
module so that splits, losses, and significance tests are identical across
model families and the G4 multiple-testing ledger stays honest.
"""

from moonshot.eval import (
    # splitters
    WalkForwardSplit,
    walk_forward_splits,
    daily_splits,
    monthly_splits,
    # metrics
    pinball_loss,
    crps_quantile,
    mase,
    mase_scale,
    qlike,
    empirical_coverage,
    band_coverage,
    # inference
    DMResult,
    newey_west_lrv,
    diebold_mariano,
    benjamini_hochberg,
    # leakage guards
    LeakageError,
    assert_features_at_origin,
    assert_no_test_leakage,
    validate_split,
)

__all__ = [
    "WalkForwardSplit",
    "walk_forward_splits",
    "daily_splits",
    "monthly_splits",
    "pinball_loss",
    "crps_quantile",
    "mase",
    "mase_scale",
    "qlike",
    "empirical_coverage",
    "band_coverage",
    "DMResult",
    "newey_west_lrv",
    "diebold_mariano",
    "benjamini_hochberg",
    "LeakageError",
    "assert_features_at_origin",
    "assert_no_test_leakage",
    "validate_split",
]
