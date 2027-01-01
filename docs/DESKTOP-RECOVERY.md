# Luna OS desktop recovery

Luna OS uses one supervised Waybar. The `ghost-shell` command keeps its
original name for compatibility.

## Restore Waybar

    ghost-shell fallback

Super+Shift+B and Super+Alt+N also request the normal bar. The supervisor
refuses to take over an unmanaged Waybar or launch a second one.

If Waybar exits twice in a row within 30 seconds of each launch, the
supervisor tries a minimal, high-contrast Luna OS bar with a clock. It
uses temporary files under the session runtime directory, leaving your
Waybar configuration, CSS and saved preferences unchanged. You can also
request this layout directly from a terminal in the active Hyprland session:

    ghost-shell rescue

Check `ghost-shell logs` for the failure, repair the normal configuration,
then run `ghost-shell normal` to retry it. The recovery layout cannot restore
a missing Waybar binary or a disconnected display. It is not automatically
triggered by a process that stays alive but is hidden.

## Reload Hyprland

    hyprctl reload

## Desktop diagnostics

    ghost-health

## Desktop logs

    ghost-shell logs

## Emergency terminal

Press Super + Shift + T.

If the graphical session is unavailable,
switch to a virtual console using Ctrl + Alt + F3
and authenticate using your configured credentials.

## Automatic login fallback

Fresh ISO sessions use ghost-session-guard to validate the selected Hyprland
configuration with the compositor's own verifier before launch. A missing
or invalid configuration, or a verifier timeout, selects a minimal temporary
Lua configuration in the private runtime directory, after validating that
configuration too. No user config files are replaced, no snapshots are
restored automatically, and no automatic retries are attempted. Recovery
offers a Kitty terminal (Super+Enter) and logout (Super+Shift+E). Use
Ctrl+Alt+F3 if both configurations fail. The fallback does not restore full
desktop features. The verifier executes user Lua as the normal user; this
is not a sandbox for untrusted configurations.

Run `ghost-session-guard --check` to test the selection without starting a
second compositor. An existing installed session wrapper must be updated by
an authorized administrator before automatic login fallback is active there.
Do not run --session from inside a running graphical session.
