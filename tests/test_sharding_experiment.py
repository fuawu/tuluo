from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sharding" / "experiment.py"
SPEC = spec_from_file_location("sharding_experiment", SCRIPT)
assert SPEC and SPEC.loader
EXPERIMENT = module_from_spec(SPEC)
SPEC.loader.exec_module(EXPERIMENT)


def test_event_rows_keep_event_and_topic_ids_consistent():
    event, topics = EXPERIMENT.event_rows(0)

    assert event[0] == EXPERIMENT.BASE_ID
    assert [topic[1] for topic in topics] == [event[0], event[0]]
    assert [topic[0] for topic in topics] == [event[0] * 2, event[0] * 2 + 1]
    assert {topic[2] for topic in topics} == {1, 18}


def test_event_timestamps_are_monotonic():
    first, _ = EXPERIMENT.event_rows(0)
    second, _ = EXPERIMENT.event_rows(1)

    delta = (second[4] - first[4]).total_seconds()
    assert delta == EXPERIMENT.EVENT_INTERVAL_SECONDS


def test_event_ids_are_balanced_across_three_shards():
    counts = [0, 0, 0]
    for index in range(3000):
        event, _ = EXPERIMENT.event_rows(index)
        counts[event[0] % 3] += 1

    assert counts == [1000, 1000, 1000]
