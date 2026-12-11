"""GTK control panel for the SwipeSwitch user service, settings, and diagnostics."""
from __future__ import annotations

import dataclasses
import logging
import threading

from .config import Config, load_config, save_config
from .input.listener import list_touchpad_devices
from .service import SwipeSwitchService

log = logging.getLogger(__name__)

GESTURE_CHEAT_SHEET: tuple[tuple[str, str], ...] = (
    ("3 fingers left / right", "Switch between open windows"),
    ("3 fingers up", "Open Task View"),
    ("3 fingers down", "Show Desktop / restore windows"),
    ("4 fingers left / right", "Switch virtual workspace"),
)


def default_form_values() -> dict[str, object]:
    """Return default setting values derived from Config."""
    defaults = Config()
    return {
        "touchpad_device": defaults.touchpad_device,
        "step_px": defaults.step_px,
        "show_threshold_px": defaults.show_threshold_px,
        "gesture_timeout": defaults.gesture_timeout,
        "thumb_budget_ms": defaults.thumb_budget_ms,
        "order": defaults.order,
        "theme": defaults.theme,
        "invert_direction": defaults.invert_direction,
        "current_workspace_only": defaults.current_workspace_only,
        "workspace_wrap": defaults.workspace_wrap,
        "use_unaccelerated": defaults.use_unaccelerated,
        "thumbnails": defaults.thumbnails,
    }


def apply_form_values(cfg: Config, values: dict[str, object]) -> Config:
    """Return a validated Config copy updated from *values*."""
    updated = dataclasses.replace(
        cfg,
        touchpad_device=str(values["touchpad_device"]).strip() or "auto",
        step_px=int(values["step_px"]),
        show_threshold_px=int(values["show_threshold_px"]),
        gesture_timeout=round(float(values["gesture_timeout"]), 2),
        thumb_budget_ms=int(values["thumb_budget_ms"]),
        order=str(values["order"]),
        theme=str(values["theme"]),
        invert_direction=bool(values["invert_direction"]),
        current_workspace_only=bool(values["current_workspace_only"]),
        workspace_wrap=bool(values["workspace_wrap"]),
        use_unaccelerated=bool(values["use_unaccelerated"]),
        thumbnails=bool(values["thumbnails"]),
    )
    return updated.validate()


def format_diagnostics_report(info: dict[str, str], logs: str) -> str:
    """Format environment diagnostics and logs for display or clipboard export."""
    header = "\n".join(f"{key}: {value}" for key, value in info.items())
    return f"{header}\n\n--- Recent Service Logs ---\n{logs.strip()}"


def main() -> int:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk
    except (ImportError, ValueError) as exc:
        raise SystemExit(
            "SwipeSwitch Control Panel requires GTK 3. Install python3-gi and "
            "gir1.2-gtk-3.0."
        ) from exc

    manager = SwipeSwitchService()

    class ControlPanel(Gtk.Window):
        def __init__(self):
            super().__init__(title="SwipeSwitch")
            self.set_border_width(18)
            self.set_default_size(520, 480)
            self.set_resizable(True)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.connect("destroy", Gtk.main_quit)

            self._service_busy = False
            self._diag_busy = False
            self._last_info: dict[str, str] = {}
            self._last_logs = ""

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            self.add(outer)

            heading = Gtk.Label()
            heading.set_markup('<span size="x-large" weight="bold">SwipeSwitch</span>')
            heading.set_halign(Gtk.Align.START)
            outer.pack_start(heading, False, False, 0)

            description = Gtk.Label(label="Manage your touchpad gestures")
            description.set_halign(Gtk.Align.START)
            description.get_style_context().add_class("dim-label")
            outer.pack_start(description, False, False, 0)

            self.notebook = Gtk.Notebook()
            outer.pack_start(self.notebook, True, True, 0)

            self._build_service_tab()
            self._build_settings_tab()
            self._build_diagnostics_tab()
            self.notebook.connect("switch-page", self.on_page_switched)

            self.refresh_status()
            self.refresh_diagnostics()
            GLib.timeout_add_seconds(2, self.refresh_status)

        def _build_service_tab(self) -> None:
            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            root.set_border_width(16)
            self.notebook.append_page(root, Gtk.Label(label="Service"))

            status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            status_row.set_margin_top(5)
            root.pack_start(status_row, False, False, 0)

            self.indicator = Gtk.Label()
            self.indicator.set_use_markup(True)
            status_row.pack_start(self.indicator, False, False, 0)

            self.status_label = Gtk.Label()
            self.status_label.set_halign(Gtk.Align.START)
            self.status_label.set_xalign(0)
            status_row.pack_start(self.status_label, True, True, 0)

            self.service_spinner = Gtk.Spinner()
            status_row.pack_end(self.service_spinner, False, False, 0)

            button_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            root.pack_start(button_row, False, False, 0)

            self.toggle_button = Gtk.Button(label="Start SwipeSwitch")
            self.toggle_button.set_size_request(-1, 42)
            self.toggle_button.get_style_context().add_class("suggested-action")
            self.toggle_button.connect("clicked", self.on_toggle)
            button_row.pack_start(self.toggle_button, True, True, 0)

            self.restart_button = Gtk.Button(label="Restart")
            self.restart_button.set_size_request(110, 42)
            self.restart_button.connect("clicked", self.on_restart)
            button_row.pack_start(self.restart_button, False, False, 0)

            self.autostart = Gtk.CheckButton(label="Launch automatically when I log in")
            self.autostart.set_active(manager.is_autostart_enabled())
            self.autostart_handler = self.autostart.connect("toggled", self.on_autostart_toggled)
            root.pack_start(self.autostart, False, False, 0)

            cheat_expander = Gtk.Expander(label="Gesture Reference")
            cheat_grid = Gtk.Grid(column_spacing=16, row_spacing=6)
            cheat_grid.set_margin_top(8)
            cheat_grid.set_margin_start(8)
            for row_idx, (gesture, action) in enumerate(GESTURE_CHEAT_SHEET):
                g_label = Gtk.Label(label=gesture)
                g_label.set_halign(Gtk.Align.START)
                g_label.set_xalign(0)
                a_label = Gtk.Label(label=action)
                a_label.set_halign(Gtk.Align.START)
                a_label.set_xalign(0)
                a_label.get_style_context().add_class("dim-label")
                cheat_grid.attach(g_label, 0, row_idx, 1, 1)
                cheat_grid.attach(a_label, 1, row_idx, 1, 1)
            cheat_expander.add(cheat_grid)
            root.pack_start(cheat_expander, False, False, 0)

            footer = Gtk.Label(
                label="Stopping SwipeSwitch does not disable your touchpad or system libinput."
            )
            footer.set_line_wrap(True)
            footer.set_halign(Gtk.Align.START)
            footer.get_style_context().add_class("dim-label")
            root.pack_end(footer, False, False, 0)

        def _build_settings_tab(self) -> None:
            self._cfg: Config = load_config()
            outer_settings = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            outer_settings.set_border_width(14)
            self.notebook.append_page(outer_settings, Gtk.Label(label="Settings"))

            scrolled = Gtk.ScrolledWindow()
            scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            outer_settings.pack_start(scrolled, True, True, 0)

            settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            settings_box.set_margin_end(6)
            scrolled.add(settings_box)

            grid = Gtk.Grid(column_spacing=14, row_spacing=8)
            settings_box.pack_start(grid, False, False, 0)

            self.device_combo = Gtk.ComboBoxText()
            self._populate_touchpad_choices(self._cfg.touchpad_device)
            self._add_setting_row(grid, 0, "Touchpad device", self.device_combo)

            self.step_spin = Gtk.SpinButton.new_with_range(20, 300, 5)
            self.step_spin.set_value(self._cfg.step_px)
            self._add_setting_row(grid, 1, "Swipe step distance (px)", self.step_spin)

            self.threshold_spin = Gtk.SpinButton.new_with_range(10, 150, 5)
            self.threshold_spin.set_value(self._cfg.show_threshold_px)
            self._add_setting_row(grid, 2, "Activation threshold (px)", self.threshold_spin)

            self.timeout_spin = Gtk.SpinButton.new_with_range(0.5, 10.0, 0.5)
            self.timeout_spin.set_digits(1)
            self.timeout_spin.set_value(self._cfg.gesture_timeout)
            self._add_setting_row(grid, 3, "Gesture timeout (s)", self.timeout_spin)

            self.thumb_budget_spin = Gtk.SpinButton.new_with_range(50, 1000, 25)
            self.thumb_budget_spin.set_value(self._cfg.thumb_budget_ms)
            self._add_setting_row(grid, 4, "Thumbnail budget (ms)", self.thumb_budget_spin)

            self.order_combo = Gtk.ComboBoxText()
            for opt in ("mru", "fixed"):
                self.order_combo.append(opt, opt)
            self.order_combo.set_active_id(self._cfg.order)
            self._add_setting_row(grid, 5, "Window order", self.order_combo)

            self.theme_combo = Gtk.ComboBoxText()
            for opt in ("dark", "light", "auto"):
                self.theme_combo.append(opt, opt)
            self.theme_combo.set_active_id(self._cfg.theme)
            self._add_setting_row(grid, 6, "Overlay theme", self.theme_combo)

            self.invert_check = Gtk.CheckButton(label="Invert horizontal swipe direction")
            self.invert_check.set_active(self._cfg.invert_direction)
            settings_box.pack_start(self.invert_check, False, False, 0)

            self.workspace_only_check = Gtk.CheckButton(label="Only switch windows on current workspace")
            self.workspace_only_check.set_active(self._cfg.current_workspace_only)
            settings_box.pack_start(self.workspace_only_check, False, False, 0)

            self.workspace_wrap_check = Gtk.CheckButton(label="Wrap around at first/last workspace")
            self.workspace_wrap_check.set_active(self._cfg.workspace_wrap)
            settings_box.pack_start(self.workspace_wrap_check, False, False, 0)

            self.unaccel_check = Gtk.CheckButton(label="Use unaccelerated touchpad deltas")
            self.unaccel_check.set_active(self._cfg.use_unaccelerated)
            settings_box.pack_start(self.unaccel_check, False, False, 0)

            self.thumbs_check = Gtk.CheckButton(label="Capture window preview thumbnails")
            self.thumbs_check.set_active(self._cfg.thumbnails)
            settings_box.pack_start(self.thumbs_check, False, False, 0)

            for widget, sig in (
                (self.device_combo, "changed"),
                (self.step_spin, "value-changed"),
                (self.threshold_spin, "value-changed"),
                (self.timeout_spin, "value-changed"),
                (self.thumb_budget_spin, "value-changed"),
                (self.order_combo, "changed"),
                (self.theme_combo, "changed"),
                (self.invert_check, "toggled"),
                (self.workspace_only_check, "toggled"),
                (self.workspace_wrap_check, "toggled"),
                (self.unaccel_check, "toggled"),
                (self.thumbs_check, "toggled"),
            ):
                widget.connect(sig, self._on_setting_modified)

            save_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            save_button = Gtk.Button(label="Save & Apply")
            save_button.get_style_context().add_class("suggested-action")
            save_button.connect("clicked", self.on_save_settings)
            save_row.pack_start(save_button, False, False, 0)

            reset_button = Gtk.Button(label="Reset to Defaults")
            reset_button.connect("clicked", self.on_reset_defaults)
            save_row.pack_start(reset_button, False, False, 0)

            self.save_status = Gtk.Label(label="")
            self.save_status.set_halign(Gtk.Align.START)
            self.save_status.get_style_context().add_class("dim-label")
            save_row.pack_start(self.save_status, True, True, 0)
            outer_settings.pack_end(save_row, False, False, 0)

        def _build_diagnostics_tab(self) -> None:
            diag_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            diag_box.set_border_width(16)
            self.diag_page_index = self.notebook.append_page(diag_box, Gtk.Label(label="Diagnostics"))

            self.diag_label = Gtk.Label()
            self.diag_label.set_halign(Gtk.Align.START)
            self.diag_label.set_xalign(0)
            self.diag_label.set_line_wrap(True)
            self.diag_label.set_selectable(True)
            diag_box.pack_start(self.diag_label, False, False, 0)

            scrolled = Gtk.ScrolledWindow()
            scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            scrolled.set_min_content_height(180)
            self.log_view = Gtk.TextView()
            self.log_view.set_editable(False)
            self.log_view.set_monospace(True)
            scrolled.add(self.log_view)
            diag_box.pack_start(scrolled, True, True, 0)

            action_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            self.refresh_diag_button = Gtk.Button(label="Refresh Diagnostics")
            self.refresh_diag_button.connect("clicked", lambda _btn: self.refresh_diagnostics())
            action_row.pack_start(self.refresh_diag_button, False, False, 0)

            copy_btn = Gtk.Button(label="Copy Diagnostics")
            copy_btn.connect("clicked", self.on_copy_diagnostics)
            action_row.pack_start(copy_btn, False, False, 0)

            self.diag_status = Gtk.Label(label="")
            self.diag_status.set_halign(Gtk.Align.START)
            self.diag_status.get_style_context().add_class("dim-label")
            action_row.pack_start(self.diag_status, True, True, 0)
            diag_box.pack_start(action_row, False, False, 0)

        def _populate_touchpad_choices(self, selected: str) -> None:
            self.device_combo.append("auto", "Auto-detect touchpad")
            seen = {"auto"}
            try:
                for path, name in list_touchpad_devices():
                    if path not in seen:
                        self.device_combo.append(path, f"{name} ({path})")
                        seen.add(path)
            except Exception:
                pass
            if selected and selected not in seen:
                self.device_combo.append(selected, selected)
            self.device_combo.set_active_id(selected if selected else "auto")

        @staticmethod
        def _add_setting_row(grid, row: int, label_text: str, widget) -> None:
            label = Gtk.Label(label=label_text)
            label.set_halign(Gtk.Align.START)
            label.set_xalign(0)
            grid.attach(label, 0, row, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, row, 1, 1)

        def _on_setting_modified(self, *_args) -> None:
            self.save_status.set_text("Unsaved changes")

        def show_error(self, message: str) -> None:
            dialog = Gtk.MessageDialog(
                transient_for=self,
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.ERROR,
                buttons=Gtk.ButtonsType.CLOSE,
                text="SwipeSwitch could not complete that action",
            )
            dialog.format_secondary_text(message)
            dialog.run()
            dialog.destroy()

        def _set_service_busy(self, busy: bool) -> None:
            self._service_busy = busy
            self.toggle_button.set_sensitive(not busy)
            self.restart_button.set_sensitive(not busy)
            if busy:
                self.service_spinner.start()
            else:
                self.service_spinner.stop()

        def _run_service_action(self, action) -> None:
            if self._service_busy:
                return
            self._set_service_busy(True)

            def worker():
                error: str | None = None
                try:
                    action()
                except Exception as exc:
                    error = str(exc)

                def finish():
                    self._set_service_busy(False)
                    if error is not None:
                        self.show_error(error)
                    self.refresh_status()
                    return False

                GLib.idle_add(finish)

            threading.Thread(target=worker, daemon=True).start()

        def refresh_status(self):
            if self._service_busy:
                return GLib.SOURCE_CONTINUE
            try:
                running = manager.is_running()
            except Exception as exc:  # status should never crash the panel
                log.warning("Could not query SwipeSwitch service: %s", exc)
                self.status_label.set_text("Stopped · service manager unavailable")
                self.indicator.set_markup('<span foreground="#d97706">●</span>')
                self.toggle_button.set_label("Start SwipeSwitch")
                self.restart_button.set_sensitive(False)
                return GLib.SOURCE_CONTINUE

            self.restart_button.set_sensitive(running)
            if running:
                self.indicator.set_markup('<span foreground="#16a34a">●</span>')
                self.status_label.set_text("Running")
                self.toggle_button.set_label("Stop SwipeSwitch")
                self.toggle_button.get_style_context().remove_class("suggested-action")
                self.toggle_button.get_style_context().add_class("destructive-action")
            else:
                self.indicator.set_markup('<span foreground="#9ca3af">●</span>')
                self.status_label.set_text("Stopped")
                self.toggle_button.set_label("Start SwipeSwitch")
                self.toggle_button.get_style_context().remove_class("destructive-action")
                self.toggle_button.get_style_context().add_class("suggested-action")
            return GLib.SOURCE_CONTINUE

        def on_toggle(self, _button):
            self._run_service_action(
                lambda: manager.stop() if manager.is_running() else manager.start()
            )

        def on_restart(self, _button):
            self._run_service_action(manager.restart)

        def on_save_settings(self, _button) -> None:
            try:
                values = {
                    "touchpad_device": self.device_combo.get_active_id() or "auto",
                    "step_px": self.step_spin.get_value(),
                    "show_threshold_px": self.threshold_spin.get_value(),
                    "gesture_timeout": self.timeout_spin.get_value(),
                    "thumb_budget_ms": self.thumb_budget_spin.get_value(),
                    "order": self.order_combo.get_active_id() or "mru",
                    "theme": self.theme_combo.get_active_id() or "dark",
                    "invert_direction": self.invert_check.get_active(),
                    "current_workspace_only": self.workspace_only_check.get_active(),
                    "workspace_wrap": self.workspace_wrap_check.get_active(),
                    "use_unaccelerated": self.unaccel_check.get_active(),
                    "thumbnails": self.thumbs_check.get_active(),
                }
                self._cfg = apply_form_values(self._cfg, values)
                save_config(self._cfg)
                reloaded = manager.reload_config()
                self.save_status.set_text(
                    "Saved and reloaded running service."
                    if reloaded
                    else "Saved. Start SwipeSwitch to apply."
                )
            except Exception as exc:
                self.show_error(str(exc))

        def on_reset_defaults(self, _button) -> None:
            defaults = default_form_values()
            self.device_combo.set_active_id(str(defaults["touchpad_device"]))
            self.step_spin.set_value(int(defaults["step_px"]))
            self.threshold_spin.set_value(int(defaults["show_threshold_px"]))
            self.timeout_spin.set_value(float(defaults["gesture_timeout"]))
            self.thumb_budget_spin.set_value(int(defaults["thumb_budget_ms"]))
            self.order_combo.set_active_id(str(defaults["order"]))
            self.theme_combo.set_active_id(str(defaults["theme"]))
            self.invert_check.set_active(bool(defaults["invert_direction"]))
            self.workspace_only_check.set_active(bool(defaults["current_workspace_only"]))
            self.workspace_wrap_check.set_active(bool(defaults["workspace_wrap"]))
            self.unaccel_check.set_active(bool(defaults["use_unaccelerated"]))
            self.thumbs_check.set_active(bool(defaults["thumbnails"]))
            self.save_status.set_text("Defaults loaded (click Save & Apply to persist)")

        def refresh_diagnostics(self) -> None:
            if self._diag_busy:
                return
            self._diag_busy = True
            self.refresh_diag_button.set_sensitive(False)
            self.diag_status.set_text("Refreshing...")

            def worker():
                info = manager.diagnostics()
                logs = manager.recent_logs()

                def finish():
                    self._diag_busy = False
                    self.refresh_diag_button.set_sensitive(True)
                    self._last_info = info
                    self._last_logs = logs
                    summary = "\n".join(f"{key}: {value}" for key, value in info.items())
                    self.diag_label.set_text(summary)
                    self.log_view.get_buffer().set_text(logs)
                    self.diag_status.set_text("")
                    return False

                GLib.idle_add(finish)

            threading.Thread(target=worker, daemon=True).start()

        def on_copy_diagnostics(self, _button) -> None:
            report = format_diagnostics_report(self._last_info, self._last_logs)
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text(report, -1)
            self.diag_status.set_text("Copied to clipboard")

        def on_page_switched(self, _notebook, _page, page_num: int) -> None:
            if page_num == self.diag_page_index:
                self.refresh_diagnostics()

        def on_autostart_toggled(self, button):
            try:
                manager.set_autostart(button.get_active())
            except Exception as exc:
                button.handler_block(self.autostart_handler)
                button.set_active(not button.get_active())
                button.handler_unblock(self.autostart_handler)
                self.show_error(str(exc))

    panel = ControlPanel()
    panel.show_all()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
