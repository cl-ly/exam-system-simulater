# -*- coding: utf-8 -*-
"""成员 1：招生计划切分（任务书第二章、Issue #6 P0）。"""
import pytest

from backend.app.engine import split_total_quota


@pytest.mark.parametrize('total,expected', [
    (400, (40, 200, 160)),
    (405, (40, 202, 163)),
    (401, (40, 200, 161)),
    (399, (39, 199, 161)),
    (10, (1, 5, 4)),
    (1, (0, 0, 1)),
    (0, (0, 0, 0)),
])
def test_split_third_batch_with_self_recruit(total, expected):
    out = split_total_quota(total, unified_batch=3, self_recruit=True)
    assert (out['self'], out['quota'], out['unified']) == expected
    assert sum(out.values()) == total


def test_split_third_batch_without_self_recruit():
    out = split_total_quota(405, unified_batch=3, self_recruit=False)
    assert (out['self'], out['quota'], out['unified']) == (0, 202, 203)


def test_split_third_batch_without_quota():
    out = split_total_quota(405, unified_batch=3, self_recruit=True, quota_enabled=False)
    assert (out['self'], out['quota'], out['unified']) == (40, 0, 365)


def test_split_fourth_batch_has_no_first_or_second_batch():
    out = split_total_quota(405, unified_batch=4, self_recruit=True, quota_enabled=True)
    assert (out['self'], out['quota'], out['unified']) == (0, 0, 405)


@pytest.mark.parametrize('total', [-1, 1.5, '400', None, True])
def test_split_rejects_invalid_total(total):
    with pytest.raises(ValueError):
        split_total_quota(total)


@pytest.mark.parametrize('batch', [1, 2, 5, None])
def test_split_rejects_invalid_unified_batch(batch):
    with pytest.raises(ValueError):
        split_total_quota(400, unified_batch=batch)
