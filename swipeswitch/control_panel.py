"""Small GTK control panel for the SwipeSwitch user service."""
from __future__ import annotations

import logging

from .config import Config, load_config, save_config
from .service import SwipeSwitchService

log = logging.getLogger(__name__)


def main() -> int:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk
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
            self.set_default_size(500, 420)
            self.set_resizable(True)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.connect("destroy", Gtk.main_quit)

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

            notebook = Gtk.Notebook()
            outer.pack_start(notebook, True, True, 0)

            # --- Service tab ---
            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            root.set_border_width(16)
            notebook.append_page(root, Gtk.Label(label="Service"))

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

            self.toggle_button = Gtk.Button(label="Start SwipeSwitch")
            self.toggle_button.set_size_request(-1, 42)
            self.toggle_button.get_style_context().add_class("suggested-action")
            self.toggle_button.connect("clicked", self.on_toggle)
            root.pack_start(self.toggle_button, False, False, 0)

            self.autostart = Gtk.CheckButton(label="Launch automatically when I log in")
            self.autostart.set_active(manager.is_autostart_enabled())
            self.autostart_handler = self.autostart.connect("toggled", self.on_autostart_toggled)
            root.pack_start(self.autostart, False, False, 0)

            footer = Gtk.Label(
                label="Stopping SwipeSwitch does not disable your touchpad or system libinput."
            )
            footer.set_line_wrap(True)
            footer.set_halign(Gtk.Align.START)
            footer.get_style_context().add_class("dim-label")
            root.pack_start(footer, False, False, 0)

            # --- Settings tab ---
            self._cfg: Config = load_config()
            settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            settings_box.set_border_width(16)
            notebook.append_page(settings_box, Gtk.Label(label="Settings"))

            grid = Gtk.Grid(column_spacing=14, row_spacing=10)
            settings_box.pack_start(grid, False, False, 0)

            self.step_spin = Gtk.SpinButton.new_with_range(20, 300, 5)
            self.step_spin.set_value(self._cfg.step_px)
            self._add_setting_row(grid, 0, "Swipe step distance (px)", self.step_spin)

            self.threshold_spin = Gtk.SpinButton.new_with_range(10, 150, 5)
            self.threshold_spin.set_value(self._cfg.show_threshold_px)
            self._add_setting_row(grid, 1, "Activation threshold (px)", self.threshold_spin)

            self.order_combo = Gtk.ComboBoxText()
            for opt in ("mru", "fixed"):
                self.order_combo.append(opt, opt)
            self.order_combo.set_active_id(self._cfg.order)
            self._add_setting_row(grid, 2, "Window order", self.order_combo)

            self.theme_combo = Gtk.ComboBoxText()
            for opt in ("dark", "light", "auto"):
                self.theme_combo.append(opt, opt)
            self.theme_combo.set_active_id(self._cfg.theme)
            self._add_setting_row(grid, 3, "Overlay theme", self.theme_combo)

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

            save_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            save_button = Gtk.Button(label="Save & Apply")
            save_button.get_style_context().add_class("suggested-action")
            save_button.connect("clicked", self.on_save_settings)
            save_row.pack_start(save_button, False, False, 0)

            self.save_status = Gtk.Label(label="")
            self.save_status.set_halign(Gtk.Align.START)
            self.save_status.get_style_context().add_class("dim-label")
            save_row.pack_start(self.save_status, True, True, 0)
            settings_box.pack_end(save_row, False, False, 0)

            # --- Diagnostics tab ---
            diag_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            diag_box.set_border_width(16)
            notebook.append_page(diag_box, Gtk.Label(label="Diagnostics"))

            self.diag_label = Gtk.Label()
            self.diag_label.set_halign(Gtk.Align.START)
            self.diag_label.set_xalign(0)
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

            refresh_btn = Gtk.Button(label="Refresh Diagnostics")
            refresh_btn.set_halign(Gtk.Align.START)
            refresh_btn.connect("clicked", lambda _btn: self.refresh_diagnostics())
            diag_box.pack_start(refresh_btn, False, False, 0)

            self.refresh_status()
            self.refresh_diagnostics()
            GLib.timeout_add_seconds(2, self.refresh_status)

        @staticmethod
        def _add_setting_row(grid, row: int, label_text: str, widget) -> None:
            label = Gtk.Label(label=label_text)
            label.set_halign(Gtk.Align.START)
            label.set_xalign(0)
            grid.attach(label, 0, row, 1, 1)
            widget.set_hexpand(True)
            grid.attach(widget, 1, row, 1, 1)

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

        def refresh_status(self):
            try:
                running = manager.is_running()
            except Exception as exc:  # status should never crash the panel
                log.warning("Could not query SwipeSwitch service: %s", exc)
                running = False
                self.status_label.set_text("Stopped · service manager unavailable")
                self.indicator.set_markup('<span foreground="#d97706">●</span>')
                self.toggle_button.set_label("Start SwipeSwitch")
                return GLib.SOURCE_CONTINUE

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
            try:
                if manager.is_running():
                    manager.stop()
                else:
                    manager.start()
            except Exception as exc:
                self.show_error(str(exc))
            self.refresh_status()

        def on_save_settings(self, _button) -> None:
            try:
                self._cfg.step_px = int(self.step_spin.get_value())
                self._cfg.show_threshold_px = int(self.threshold_spin.get_value())
                self._cfg.order = self.order_combo.get_active_id() or "mru"
                self._cfg.theme = self.theme_combo.get_active_id() or "dark"
                self._cfg.invert_direction = self.invert_check.get_active()
                self._cfg.current_workspace_only = self.workspace_only_check.get_active()
                self._cfg.workspace_wrap = self.workspace_wrap_check.get_active()
                self._cfg.use_unaccelerated = self.unaccel_check.get_active()
                self._cfg.thumbnails = self.thumbs_check.get_active()
                save_config(self._cfg)
                reloaded = manager.reload_config()
                self.save_status.set_text(
                    "Saved and reloaded running service."
                    if reloaded
                    else "Saved. Start SwipeSwitch to apply."
                )
            except Exception as exc:
                self.show_error(str(exc))

        def refresh_diagnostics(self) -> None:
            info = manager.diagnostics()
            summary = "\n".join(f"{key}: {value}" for key, value in info.items())
            self.diag_label.set_text(summary)
            buf = self.log_view.get_buffer()
            buf.set_text(manager.recent_logs())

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
