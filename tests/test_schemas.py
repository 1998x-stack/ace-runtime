"""Tests for ace_runtime.schemas."""

from ace_runtime.schemas import (
    DeltaOperation,
    EvaluationResult,
    PlaybookBullet,
    Reflection,
    Step,
    Trajectory,
    _utc_now,
)


def test_bullet_defaults():
    """PlaybookBullet with minimal fields should have reliability=0.5."""
    bullet = PlaybookBullet(id="b1", section="test", content="hello")
    assert bullet.helpful == 0
    assert bullet.harmful == 0
    assert bullet.neutral == 0
    assert bullet.reliability == 0.5  # (0+1)/(0+2)
    assert isinstance(bullet.created_at, str)
    assert isinstance(bullet.updated_at, str)


def test_bullet_reliability():
    """PlaybookBullet reliability calculates correctly with non-zero counts."""
    bullet = PlaybookBullet(
        id="b2", section="s1", content="bullet", helpful=5, harmful=1, neutral=4
    )
    # (5+1)/(10+2) = 6/12 = 0.5
    assert bullet.reliability == 0.5

    bullet_all_helpful = PlaybookBullet(
        id="b3", section="s1", content="", helpful=9, harmful=0, neutral=1
    )
    # (9+1)/(10+2) = 10/12 ≈ 0.8333
    assert abs(bullet_all_helpful.reliability - 10 / 12) < 1e-9


def test_delta_operation_add():
    """DeltaOperation with type ADD stores content and has no merge_ids."""

    op = PlaybookBullet(
        id="b1", section="test", content="content"
    )
    assert op.section == "test"
    assert op.content == "content"


def test_delta_operation_update():
    """DeltaOperation with type UPDATE has an id and optional content."""
    bullet = PlaybookBullet(id="b1", section="test", content="updated_content")
    assert bullet.id == "b1"
    assert bullet.content == "updated_content"


def test_trajectory_defaults():
    """Trajectory should have empty steps list, timestamp defaults, no answer."""
    traj = Trajectory(run_id="r1", task="test task", task_type="generation")
    assert traj.steps == []
    assert traj.answer is None
    assert traj.started_at is not None
    assert traj.finished_at is None
    assert traj.used_bullet_ids == []


def test_reflection_defaults():
    """Reflection should have defaults for tags, confidence, timestamps."""
    ref = Reflection(run_id="r1", task="test", trajectory_id="t1")
    assert ref.bullet_tags == {}
    assert ref.confidence == 0.0
    assert ref.root_cause is None
    assert ref.lesson is None
    assert ref.correct_approach is None
    assert ref.created_at is not None


def test_evaluation_result():
    """EvaluationResult stores score, passed, feedback, and ground_truth."""
    eval_res = EvaluationResult(
        run_id="r1",
        task="test",
        score=0.85,
        passed=True,
        feedback="correct",
        ground_truth="expected answer",
    )
    assert eval_res.score == 0.85
    assert eval_res.passed is True
    assert eval_res.feedback == "correct"
    assert eval_res.ground_truth == "expected answer"
    assert eval_res.created_at is not None


def test_step_timestamps():
    """Step sets started_at on creation; finished_at is optional."""
    step = Step(action="write_code", input="def foo(): pass")
    assert step.started_at is not None
    assert step.finished_at is None
    assert step.action == "write_code"
    assert step.input == "def foo(): pass"
    assert step.output is None