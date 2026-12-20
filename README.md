# RPi5-FPLC-Controller-GUI

An open-source retrofit controller and GUI for Pharmacia FPLC systems, built around two Raspberry Pi 5 boards. One Pi drives the hardware directly (pumps, system valve, UV monitor acquisition, fraction collection); the other runs the operator-facing GUI (method editor, live chromatogram, run management) and talks to the first over a dedicated point-to-point Ethernet link.

## Architecture

- **Controller Pi** (`controller/`) — runs `FPLC_client.py`, which drives the P500 pump controllers, the MV-7 system valve, UV detector data acquisition, and fraction collection via GPIO/I2C. Acts as the TCP *client*, dialing out to the GUI Pi on startup.
- **GUI Pi** (`gui/`) — runs `main.py`/`gui.py` and the supporting modules (method editor, live plotting, data logging, peak analysis). Acts as the TCP *server*, accepting the controller's connection and exchanging JSON-based method/status messages with it.
- **hardware/** — circuit schematics and PCB layouts (KiCad) for the controller's interface board (FPLC_Controller_Interface; connects to the Raspberry Pi 5 through a 40-pin ribbon cable) and relay board, fabrication (Gerber) files, and CAD/enclosure design files (Fusion 360 + STEP) for the physical build.

## Status

This repository consolidates two previously separate repos (`FPLC_controller` and `FPLC_GUI`) into a single project, since the two Pis' software versions are interdependent and a single repo/release makes that much easier to track. Software is tested and in active lab use. Hardware fabrication files (Gerbers) and the bill of materials are still being assembled — see `hardware/BOM.md` and the placeholder notes under `hardware/electronics/*/gerbers/` and `hardware/enclosures/`.

## Getting started

Install instructions specific to each Pi (Python environment, systemd service for the controller, autostart entry for the GUI) are being documented in `controller/README.md` and `gui/README.md` (in progress). The accessory install files referenced there — `controller/install/fplc_client.service` and `gui/install/fplc_server.desktop` — are included as-is from the current lab deployment; file paths inside them will need adjusting to match wherever you install this on your own systems.

## License

MIT — see `LICENSE`.

## Funding acknowledgment

This work was supported by the National Science Foundation (award number to be added).

## Citation

A Zenodo archival DOI will be added here once a tagged release is published.
