import pytest

from swipeswitch.config import Config
from swipeswitch.control_panel import (
    GESTURE_CHEAT_SHEET,
    apply_form_values,
    default_form_values,
    format_diagnostics_report,
)


def test_apply_form_values_updates_and_validates_config():
    cfg = Config()
    values = default_form_values()
    values.update(
        {
            "touchpad_device": "/dev/input/event7",
            "step_px": 120,
            "show_threshold_px": 50,
            "gesture_timeout": 2.5,
            "thumb_budget_ms": 250,
            "order": "fixed",
            "theme": "light",
            "invert_direction": True,
            "current_workspace_only": False,
            "workspace_wrap": True,
            "use_unaccelerated": True,
            "thumbnails": False,
        }
    )

    updated = apply_form_values(cfg, values)
    assert updated.touchpad_device == "/dev/input/event7"
    assert updated.step_px == 120
    assert updated.show_threshold_px == 50
    assert updated.gesture_timeout == 2.5
    assert updated.thumb_budget_ms == 250
    assert updated.order == "fixed"
    assert updated.theme == "light"
    assert updated.invert_direction is True
    assert updated.current_workspace_only is False
    assert updated.workspace_wrap is True
    assert updated.use_unaccelerated is True
    assert updated.thumbnails is False


def test_apply_form_values_rejects_invalid_step_px():
    values = default_form_values()
    values["step_px"] = 0
    with pytest.raises(ValueError):
        apply_form_values(Config(), values)


def test_format_diagnostics_report_includes_fields_and_logs():
    report = format_diagnostics_report(
        {"X11 DISPLAY": ":0", "Conflicts": "None detected"},
        "line 1\nline 2\n",
    )
    assert "X11 DISPLAY: :0" in report
    assert "Conflicts: None detected" in report
    assert "line 1\nline 2" in report
    assert len(GESTURE_CHEAT_SHEET) == 4
