"""引擎包入口。"""

from .bands import build_gradient_bands, calc_auto_g1, band_of, BATCH_VOL_LIMIT
from .plan_split import split_total_quota
from .validation import validate_data, ValidationError, reject_issues
from .runner import (run_full, run_batches, resolve_rule_params, Sim,
                     compute_data_version, snapshot_data_version)
from .stats import plan_statistics, school_statistics, junior_statistics, NO_ADMISSION

__all__ = [
    'build_gradient_bands', 'calc_auto_g1', 'band_of', 'BATCH_VOL_LIMIT',
    'split_total_quota',
    'validate_data', 'ValidationError', 'reject_issues',
    'run_full', 'run_batches', 'resolve_rule_params', 'Sim',
    'compute_data_version', 'snapshot_data_version',
    'plan_statistics', 'school_statistics', 'junior_statistics', 'NO_ADMISSION',
]
