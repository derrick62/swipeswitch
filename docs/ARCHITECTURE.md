# SwipeSwitch Architecture

## Architectural objective

Keep input capture, gesture interpretation, desktop operations and presentation independent enough to test and evolve separately. Avoid abstractions that do not have a concrete responsibility.

## Target component boundaries

| Component | Responsibility |
|---|---|
| `listener.py` | Discover the selected device, run libinput and emit parsed events |
| Parser (`listener.py`) | Convert libinput text into normalised `GestureEvent` values |
| Gesture recogniser | Track lifecycle, finger count, accumulated movement, direction, thresholds, cancellation and timeout |
| `gestures.py` / `controller.py` | Classify gestures and dispatch recognised actions to the correct desktop feature |
| `tracker.py` / window service | Discover eligible windows, maintain MRU order and expose current desktop state |
| Window switcher controller | Manage selection lifecycle and activation request |
| Workspace manager | Discover and navigate virtual workspaces |
| Desktop manager | Capture visible-window snapshot and restore surviving windows |
| Task View controller | Present persistent overview and manage pointer selection/dismissal |
| `activator.py` | Activate and unminimise a selected window |
| `overlay.py` and future views | GTK presentation only; no raw input parsing |
| `thumbs.py` | Best-effort X11 window snapshot acquisition with graceful icon fallback |
| `config.py` | Load, validate and expose typed configuration |
| `__main__.py` | Compose dependencies, own process lifecycle and start the GTK loop |

## Threading model

The libinput subprocess is read by a background worker. Parsing may occur in that worker, but callbacks that affect desktop state or GTK must be dispatched to the GTK main loop using `GLib.idle_add` or an equivalent main-context mechanism. GTK widgets must never be created, mutated or destroyed from the input worker.

## Event flow

```text
libinput text line
  -> parser
  -> GestureEvent(kind, fingers, dx, dy, cancelled)
  -> recogniser lifecycle and accumulated movement
  -> recognised gesture intent
  -> router
  -> feature controller
  -> desktop service / GTK view
```

## State ownership

- The recogniser owns the in-progress gesture lifecycle.
- The window tracker owns the live eligible-window view and MRU order.
- The window switcher controller owns a selection snapshot only for the duration of a switch gesture.
- The desktop manager owns the Show Desktop snapshot until restoration or explicit invalidation.
- Task View owns its presentation lifecycle and selected item while open.
- The GTK main thread owns all UI state.

## Failure boundaries

Malformed input must not terminate the application. A failed thumbnail must not prevent selection. A closed window must be revalidated before activation or restoration. A workspace operation must not leave an active window-switcher gesture eligible for later activation. If the overlay cannot be displayed, the desktop remains usable and the action fails safely.

## Current implementation note

The 0.3.1 preview adds a horizontal preview-first switcher with a blurred desktop backdrop and incremental workspace navigation. Task View remains a separate persistent grid. Thumbnail acquisition is a synchronous best-effort snapshot at overview-open time; live refresh and performance profiling remain future work.


## Control panel and process lifecycle (0.3.6)

The gesture engine remains a foreground process. It owns the `LibinputListener`; SIGTERM reaches the existing shutdown handler, which stops the listener subprocess and exits the GTK main loop. The engine does not daemonize itself.

`swipeswitch.service` is a per-user systemd unit. The GTK control panel calls `systemctl --user start/stop/is-active swipeswitch.service` through `swipeswitch.service.SwipeSwitchService`. The control panel never invokes `sudo`, never changes input-device permissions, and never controls libinput as a system service.

Login startup is an independent per-user XDG autostart preference stored at `~/.config/autostart/swipeswitch-daemon.desktop`. Its helper imports the current graphical session environment into the user's systemd manager, then starts only the SwipeSwitch user service. The preference is disabled by default and does not implicitly start or stop the current session when changed.

For editable installs without a packaged unit, the service manager creates a user-local development unit that points to the active `swipeswitch` executable. Debian packages instead install the canonical unit under `/usr/lib/systemd/user/`.

## Control panel settings, diagnostics, and gesture wiring (0.3.7)

- `config.py` provides `save_config()` for atomic TOML writes alongside `workspace_wrap`.
- `GestureRecognizer` supports `invert_direction` for horizontal swipes, and `SwipeSwitchController` wires both `invert_direction` and `workspace_wrap` on init and `SIGHUP` reload.
- `SwipeSwitchService` exposes `restart()`, `reload_config()` (`SIGHUP`), `conflict_summary()`, `recent_logs()`, and `diagnostics()`.
- `control_panel.py` runs service and diagnostics actions off the GTK main thread via background workers + `GLib.idle_add`, and separates pure form/report helpers (`apply_form_values`, `default_form_values`, `format_diagnostics_report`) for headless unit testing.
