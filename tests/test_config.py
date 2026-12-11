import pytest

from swipeswitch.config import Config, load_config, save_config


def test_save_and_load_config_round_trip(tmp_path):
    cfg_path = tmp_path / "config.toml"
    cfg = Config(
        step_px=110,
        show_threshold_px=45,
        invert_direction=True,
        current_workspace_only=False,
        workspace_wrap=True,
        order="fixed",
        theme="light",
        use_unaccelerated=True,
        thumbnails=False,
    )

    written = save_config(cfg, cfg_path)
    assert written == cfg_path
    assert cfg_path.is_file()

    reloaded = load_config(cfg_path)
    assert reloaded.step_px == 110
    assert reloaded.show_threshold_px == 45
    assert reloaded.invert_direction is True
    assert reloaded.current_workspace_only is False
    assert reloaded.workspace_wrap is True
    assert reloaded.order == "fixed"
    assert reloaded.theme == "light"
    assert reloaded.use_unaccelerated is True
    assert reloaded.thumbnails is False


def test_save_config_rejects_invalid_values(tmp_path):
    cfg = Config(step_px=0)
    with pytest.raises(ValueError):
        save_config(cfg, tmp_path / "config.toml")
