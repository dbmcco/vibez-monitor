from vibez.source_restart import (
    MAX_SECONDS,
    START_SECONDS,
    is_fresh_crash,
    restart_delay,
    should_log_traceback,
)


def test_restart_delay_doubles_from_ten_seconds_and_caps_at_five_minutes():
    assert [restart_delay(streak) for streak in range(1, 9)] == [
        10.0,
        20.0,
        40.0,
        80.0,
        160.0,
        300.0,
        300.0,
        300.0,
    ]
    assert restart_delay(0) == START_SECONDS
    assert restart_delay(50) == MAX_SECONDS


def test_a_long_healthy_run_makes_the_next_crash_fresh():
    assert is_fresh_crash(600.0) is True
    assert is_fresh_crash(12.0) is False
    assert is_fresh_crash(None) is False


def test_traceback_only_on_the_first_crash_of_a_streak_or_after_a_healthy_run():
    # First crash of the streak: full traceback, the one that names the cause.
    assert should_log_traceback(1, 0.0) is True
    assert should_log_traceback(1, None) is True
    # 3,882 repeats in a day is what flooded sync.log on 2026-09-29.
    assert should_log_traceback(2, 0.4) is False
    assert should_log_traceback(300, 12.0) is False
    # The source ran for ten minutes, so this failure is new information.
    assert should_log_traceback(4, 600.0) is True
