"""The 429 a guarded solve gets when another run still holds the lease.

The sentence is customer-facing, and it has one job: say what is actually true.
The holder may be a request whose response died at the proxy, so the reader may
never have seen a run start. Telling that reader "you have 1 running" invents an
action they did not take, and naming a duration invents a promise nobody can keep.
"""

from suspensionlab.backend.core.inline_leases import limit_message, plan_limit


def test_the_refusal_says_a_run_from_an_earlier_request_is_still_finishing():
    message = limit_message("TRIAL", plan_limit("TRIAL"))
    assert "from an earlier request" in message
    assert "still finishing" in message


def test_the_refusal_does_not_tell_the_reader_they_started_a_run():
    for plan in ("FREE", "TRIAL", "PRO"):
        message = limit_message(plan, plan_limit(plan)).lower()
        assert "you have" not in message
        assert "you started" not in message
        assert "your current solve" not in message


def test_the_refusal_names_no_duration():
    message = limit_message("TRIAL", plan_limit("TRIAL")).lower()
    for unit in ("second", "minute", "hour", "ms"):
        assert unit not in message


def test_a_refusal_that_cannot_know_the_count_states_no_count():
    unknown = limit_message("TRIAL", plan_limit("TRIAL"))
    assert "A run from an earlier request is still finishing" in unknown
    assert "runs from earlier requests" not in unknown


def test_a_refusal_that_knows_the_count_states_it():
    several = limit_message("PRO", plan_limit("PRO"), plan_limit("PRO") + 1)
    assert "runs from earlier requests are still finishing" in several


def test_the_refusal_still_says_what_the_plan_allows():
    message = limit_message("TRIAL", plan_limit("TRIAL"))
    assert "Your plan allows" in message
    assert "upgrading raises that" in message
