"""评估脚本的指标计算：先确认数学是对的，再去谈模型好坏。"""

from core.management.commands.evaluate_clustering import confusion


def _row(score, label):
    return {"score": str(score), "label": label}


def test_perfect_separation():
    rows = [_row(0.9, "1"), _row(0.8, "1"), _row(0.2, "0"), _row(0.1, "0")]
    result = confusion(rows, "score", 0.5)
    assert (result["tp"], result["fp"], result["fn"], result["tn"]) == (2, 0, 0, 2)
    assert result["precision"] == 1.0
    assert result["recall"] == 1.0
    assert result["f1"] == 1.0


def test_false_positive_and_false_negative():
    rows = [_row(0.9, "1"), _row(0.85, "0"), _row(0.2, "1")]
    result = confusion(rows, "score", 0.5)
    assert (result["tp"], result["fp"], result["fn"], result["tn"]) == (1, 1, 1, 0)
    assert result["precision"] == 0.5
    assert result["recall"] == 0.5
    assert round(result["f1"], 4) == 0.5


def test_unlabeled_rows_are_skipped():
    rows = [_row(0.9, "1"), _row(0.95, ""), _row(0.1, "0")]
    result = confusion(rows, "score", 0.5)
    assert (result["tp"], result["tn"]) == (1, 1)
    assert result["precision"] == 1.0


def test_no_predictions_means_no_division_by_zero():
    rows = [_row(0.1, "1"), _row(0.1, "0")]
    result = confusion(rows, "score", 0.5)
    assert result["precision"] == 0.0
    assert result["recall"] == 0.0
    assert result["f1"] == 0.0
