# Icons

Desktop and menu icons for the two programs on the GUI Pi, drawn for this
project (December 2026):

- `fplc-gui` — a column with a run (play) badge: FPLC_GUI, which runs the system
- `fplc-analysis` — a chromatogram with integration limits: FPLC Analysis

`svg/` holds the drawings; `png/` holds them at 16–512 px.

To install both launchers on the desktop and in the menu:

```bash
bash ~/RPi5-FPLC-Controller-GUI/icons/install_icons.sh
```

The launchers are `gui/install/fplc_gui.desktop` and
`analysis/install/fplc_analysis.desktop`; the paths in their `Exec=` lines are
for the lab's Pi. The autostart entry `gui/install/fplc_server.desktop` uses the
same icon.
