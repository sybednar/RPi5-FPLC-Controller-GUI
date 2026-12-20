# Bill of Materials

Electronics line items will be generated from each KiCad schematic (Tools -> Generate Bill of Materials)
and cross-referenced with DigiKey part numbers. Mechanical items (Raspberry Pi boards, pumps, valve,
enclosure hardware) will be added from purchase history.

## Controller interface board - revision Dec 2026 (matches controller software 0.6.4)

The interface board (KiCad project `FPLC_Controller_Interface`) sits beside the Raspberry Pi 5 and connects to it through a 40-pin ribbon cable; the relay board connects to it through a 10-pin cable. The full priced parts list for both boards, the Pis and the enclosure is in `RPi5_FPLC_BOM.xlsx`.

| Ref | Part | Value / notes | DigiKey |
|---|---|---|---|
| U2, U3 | SN74ACT245N octal buffer, DIP-20 | Replaces SN74LVC245AN (LVC is rated to 3.6 V max; ACT runs at 5 V with TTL inputs that accept 3.3 V logic) | 296-1460-5-ND |
| C2, C3 | Ceramic capacitor, X7R, 50 V, 2.54 mm leads | 0.1 uF, one at each 245, pin 20 to GND | TBD |
| R15, R17, R18, R20 | Resistor 1/4 W | 10k to +3.3V (pump wash and speed lines idle HIGH at boot) | TBD |
| R16, R19 | Resistor 1/4 W | 10k to GND (pump RUN line idle = STANDBY at boot) | TBD |
| - | DIP-20 sockets (x2), DIP-28 socket (x1) | For U2/U3 and the MCP23017 | TBD |

### Hardware changes in this revision
- U2/U3 changed to SN74ACT245N; 0.1 uF decoupling capacitors added.
- U2 unused inputs (pins 8, 9) tied to GND.
- U2/U3 OE (pin 19) tied to GND (buffers always enabled; no GPIO7, no R14).
- R15-R20 hold the pump lines in safe states before the MCP23017 is set up.
- Removed a stray wire between SDA and +3.3V.
- SPI does not need to be disabled in /boot/firmware/config.txt.

### Notes for builders
- P-500 pressure gauge: each pump's pressure sensor sits on its outlet line, so with both pumps
  feeding one mixer, the idle pump (STANDBY) also shows system pressure. This is normal.
  Set both pumps' pressure limits (SET button) to the same value, at or below the column's
  rating, or the idle pump can trip its LIMIT lamp.

### Work in progress
- hardware/electronics/FPLC_Controller_RPI_PCB: 2-layer PCB version with a single 40-pin header.
  The routed board predates the interface-board revisions above; its schematic will be updated to match.
